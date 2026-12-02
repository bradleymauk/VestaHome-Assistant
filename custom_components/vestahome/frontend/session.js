import { validateMessage, TRANSITIONS } from './editor.js';

function dispose(unsubscribe) {
  if (!unsubscribe) return;
  try { Promise.resolve(unsubscribe()).catch(() => {}); } catch { /* Already closed. */ }
}

function validateState(state, values) {
  if(state?.history_status!==undefined&&!['idle','pending','saved','failed'].includes(state.history_status))throw new Error('Invalid History status.');
  validateMessage(state?.current, values);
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
  async connect(hass, entryId, values, {retry=false}={}) {
    const previous = entryId === this.entryId ? this.state : null;
    this.disconnect();
    this.state = previous;
    this.hass = hass;
    this.entryId = entryId;
    this.values = values;
    this.connection = hass.connection;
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
        if (event.closed) {
          // Closure is terminal for this callback, including a late first
          // payload or unsubscribe promise. Only a fresh read stream may resume.
          this.stream++;clearTimeout(this.resumeTimer);this.resumeTimer=null;
          dispose(this.unsubscribe);this.unsubscribe=null;this.ready=false;
          this.setNotice('Board unavailable. Draft retained. Reconnect to resume.',true);this.changed();
          if(event.code==='board_unavailable')this.resume(generation,this.stream);return;
        }
        if (!Number.isInteger(event.sequence) || event.sequence <= sequence) return;
        try { validateState(event.state, this.values); } catch { this.ready = false; this.setNotice('Invalid board update.',true); this.changed(); return; }
        if (sequence === 0 && /Connection lost|Unable to subscribe|Board unavailable|Invalid board update|No selected board is loaded|Unable to load boards|Waiting for Home Assistant/.test(this.notice)) this.setNotice('');
        sequence = event.sequence;
        this.state = event.state;
        this.resumeAttempt=0;
        this.ready = true;
        this.reconnecting = false;
        this.changed();
      }, { type: 'vestahome/subscribe', entry_id: this.entryId }, { resubscribe: false });
      if (generation !== this.generation || stream !== this.stream) dispose(unsubscribe);
      else this.unsubscribe = unsubscribe;
    } catch(error) {
      if (generation === this.generation && stream === this.stream) {
        const denied=['unauthorized','not_admin','auth_invalid'].includes(error?.code);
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
  get canSend() {
    return this.ready && this.connection?.connected !== false && !this.busy && this.state?.read_success &&
      this.state.publish_status !== 'sending' && this.state.readback_status !== 'pending';
  }
  async refresh() {
    if (this.busy || !this.hass || this.connection?.connected === false) return false;
    const generation = this.generation;
    this.busy = true; this.changed();
    try {
      const state = await this.hass.callWS({ type: 'vestahome/refresh', entry_id: this.entryId });
      if (generation !== this.generation) return false;
      validateState(state, this.values);
      // The stream is the observation owner. A queued promise continuation must
      // not replace a newer event from the same WebSocket message batch.
      this.setNotice('');
      return true;
    } catch {
      if (generation === this.generation) this.setNotice('Refresh failed. Last observed board retained.',true);
      return false;
    } finally {
      if (generation === this.generation) { this.busy = false; this.changed(); }
    }
  }
  async send(draft, strategy, tuning={}) {
    if (!this.canSend) return;
    const generation = this.generation;
    const revision = draft.revision;
    const message = draft.message();
    const options=strategy?{strategy,...(tuning.step_size!==undefined?{step_size:tuning.step_size}:{}),...(tuning.step_interval_ms!==undefined?{step_interval_ms:tuning.step_interval_ms}:{})}:{};
    validateMessage(message, this.values);
    this.busy = true; this.setNotice(this.state?.virtual ? 'Publishing to Playground…' : 'Sending…'); this.changed();
    try {
      await this.hass.callWS({ type: 'vestahome/send', entry_id: this.entryId,
        message: JSON.stringify(message), ...options,...(tuning.quiet_override===true?{quiet_override:true}:{}) });
      this.quietBlocked=false;
      if (generation !== this.generation) return;
      this.setNotice(this.state?.virtual ? (draft.revision === revision ? 'Published locally to Playground. No hardware contacted.' : 'Previous draft published locally to Playground. Newer edits remain unsent.') : draft.revision === revision ? 'Acknowledged. Waiting for observed readback.' : 'Previous draft acknowledged. Newer edits remain unsent.');
    } catch(error) {
      if (generation === this.generation){this.quietBlocked=error?.code==='quiet_hours';this.setNotice(this.quietBlocked?'Quiet hours blocked publication. Choose Publish again to review a one-publication override.':this.state?.virtual ? 'Playground publication not confirmed. Refresh local Current before retrying.' : 'Delivery not confirmed. Do not retry automatically; refresh before deciding.',true);}
    } finally {
      if (generation === this.generation) { this.busy = false; this.changed(); }
    }
  }
}
