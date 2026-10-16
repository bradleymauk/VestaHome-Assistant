import { Draft, ROWS, COLUMNS, CELL_COUNT, boardText, writeCopy, COLOR_VALUES, TRANSITIONS, transitionIntensity } from './editor.js';
import { BoardSession } from './session.js';
import { styles } from './styles.js';

const COLORS = new Set(COLOR_VALUES.filter(value=>value!=='Blank'));
const STATUS = { idle:'', sending:'Sending…', acknowledged:'Acknowledged · not proof of delivery', delivery_uncertain:'Delivery uncertain · refresh before deciding to send again', failed:'Send failed', cancelled_before_dispatch:'Cancelled before dispatch' };
const READBACK = { pending:'Checking observed board…', matched:'Observed board matches', different:'Observed board differs from sent snapshot', failed:'Readback failed · last observed content retained', superseded:'Previous readback superseded', idle:'' };

function setText(element,text) {
  if (element.textContent !== text) element.textContent=text;
}

function renderBoard(element, cells, display, caret = -1) {
  element.replaceChildren(...cells.map((value,index) => {
    const cell = document.createElement('span');
    cell.className = 'cell' + (index === Math.min(CELL_COUNT-1,caret) ? ' active' : '');
    cell.textContent = display[value] || '';
    if (COLORS.has(value)) cell.dataset.color = value;
    return cell;
  }));
  if (caret < 0) element.setAttribute('aria-label', 'Last observed board. ' + Array.from({length:ROWS},(_,r) => cells.slice(r*COLUMNS,(r+1)*COLUMNS).map(v => display[v] || (COLORS.has(v)?` ${v} `:' ')).join('')).join('. '));
}

class VestaHomeView extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:'open'});
    this.shadowRoot.innerHTML = `<style>${styles}</style><main><h1>VestaHome Assistant</h1><p data-loading>Loading boards…</p><button data-retry>Reconnect</button></main>`;
    this.shadowRoot.querySelector('[data-retry]').onclick = () => this.load();
    this.session = new BoardSession(() => this.update());
    this.loadGeneration = 0;
  }
  set hass(value) {
    const changed = this._hass?.connection !== value.connection;
    if (changed) { this.loadGeneration++; this.loading=false; this.session.disconnect(); this.capabilities=null; }
    this._hass = value;
    if (this.isConnected && (changed || !this.capabilities)) this.load();
  }
  get hass() { return this._hass; }
  connectedCallback() { if (this._hass) this.load(); }
  disconnectedCallback() { this.loadGeneration++; this.copyGeneration=(this.copyGeneration||0)+1; this.copyDialog?.close(); if(this.copyText) this.copyText.value=''; this.loading = false; this.session.disconnect(); }
  async load() {
    if (!this._hass || !this.isConnected || this.loading) return;
    this.loading = true;
    const generation = ++this.loadGeneration;
    try {
      const capabilities = await this._hass.callWS({type:'vestahome/capabilities'});
      if (!this.isConnected || generation !== this.loadGeneration) return;
      this.capabilities = capabilities;
      this.values = new Set(capabilities.logical_values);
      this.draft ||= new Draft(capabilities.glyphs);
      this.build();
      const requested = this.config?.entry_id || this.entryId || new URLSearchParams(location.search).get('entry_id');
      const entry = capabilities.boards.find(b=>b.entry_id === requested) || (!requested ? capabilities.boards[0] : null);
      if (entry) {
        this.entryId = entry.entry_id;
        if (this.picker) this.picker.value = this.entryId;
        this.name.textContent = entry.name;
        await this.session.connect(this._hass,this.entryId,this.values);
      } else { this.session.disconnect({preserveState:true}); this.session.notice = 'No selected board is loaded. Check integration settings, then Reconnect.'; }
      this.update();
    } catch {
      if (generation === this.loadGeneration) {
        this.session.disconnect({preserveState:true}); this.session.notice='Unable to load boards. Administrator access is required.';
        const loading = this.shadowRoot.querySelector('[data-loading]');
        if (loading) loading.textContent=this.session.notice;
        this.update();
      }
    } finally { if (generation === this.loadGeneration) { this.loading=false; this.update(); } }
  }
  wireCommon() {
    this.current = this.shadowRoot.querySelector('[data-current]');
    this.name = this.shadowRoot.querySelector('[data-name]');
    this.health = this.shadowRoot.querySelector('[data-health]');
    this.notice = this.shadowRoot.querySelector('[data-notice]');
    this.refresh = this.shadowRoot.querySelector('[data-refresh]');
    this.refresh.onclick = () => this.session.refresh();
    this.copyCurrent = document.createElement('button');
    this.copyCurrent.textContent='Copy Current';
    this.refresh.before(this.copyCurrent);
    this.copyCurrent.onclick = () => {
      if (this.session.state) this.copyBoard(this.session.state.current.bits.flat(),'Current',this.copyCurrent);
    };
    this.copyDialog = document.createElement('dialog');
    this.copyDialog.setAttribute('aria-labelledby','copy-title');
    this.copyDialog.innerHTML = `<h2 id="copy-title">Copy board text</h2><p id="copy-help">Automatic clipboard access is unavailable. Press Ctrl+C / Command+C to copy the selected text. Non-text tiles become spaces.</p><label>Board text<textarea readonly data-copy-text aria-describedby="copy-help" rows="6" wrap="off"></textarea></label><button data-copy-close>Close</button>`;
    this.shadowRoot.append(this.copyDialog);
    this.copyText = this.copyDialog.querySelector('[data-copy-text]');
    this.copyDialog.querySelector('[data-copy-close]').onclick = () => this.copyDialog.close();
    this.copyDialog.onclose = () => { this.copyText.value=''; if(this.isConnected && this.copyOrigin?.isConnected && !this.copyOrigin.disabled) this.copyOrigin.focus(); };
    this.copyNotice = document.createElement('p');
    this.copyNotice.className='muted'; this.copyNotice.setAttribute('role','status'); this.copyNotice.setAttribute('aria-atomic','true');
    this.shadowRoot.append(this.copyNotice);
    this.shadowRoot.querySelector('[data-reconnect]').onclick = () => this.load();
    this.setAttribute('finish',this.config?.finish || 'Black');
  }
  update() {
    if (!this.current || !this.capabilities) return;
    const state = this.session.state;
    renderBoard(this.current, state ? state.current.bits.flat() : Array(CELL_COUNT).fill('Blank'),this.capabilities.display);
    setText(this.health,!this.session.ready ? 'Unavailable · last observed content may be stale' : state.stale ? 'Last read failed · stale' : `Last read: ${state.last_observed_at ? new Date(state.last_observed_at).toLocaleString() : 'unknown'}`);
    const outcome = state && (READBACK[state.readback_status] || STATUS[state.publish_status]);
    setText(this.notice,(!this.session.ready ? this.session.notice : outcome || this.session.notice) || '');
    this.setDisabled(this.refresh,this.session.busy || !this.session.hass);
    this.setDisabled(this.copyCurrent,!state);
    if (this.compose) this.compose.href = `/vestahome?entry_id=${encodeURIComponent(this.entryId || '')}`;
  }
  setDisabled(control,disabled,recovery='[data-reconnect]') {
    // Only recover an action that just disabled its own focused control. Never
    // steal focus back from another control after a late reply or subscription.
    const wasFocused = this.shadowRoot.activeElement === control;
    control.disabled = disabled;
    if (disabled && wasFocused) this.shadowRoot.querySelector(recovery)?.focus();
  }
  async copyBoard(cells,label,origin) {
    const text=boardText(cells,this.capabilities.display);
    const generation=this.session.generation, load=this.loadGeneration;
    const request=this.copyGeneration=(this.copyGeneration||0)+1;
    this.copyNotice.textContent='';
    const copied=await writeCopy(text,navigator.clipboard,window.isSecureContext);
    if(!this.isConnected || generation!==this.session.generation || load!==this.loadGeneration || request!==this.copyGeneration) return;
    if(copied) { this.copyNotice.textContent=`${label} copied as plain text. Non-text tiles become spaces.`; return; }
    this.copyOrigin=origin;
    this.copyDialog.querySelector('#copy-title').textContent=`Copy ${label} text`;
    this.copyText.value=text;
    if(!this.copyDialog.open) this.copyDialog.showModal();
    this.copyText.focus(); this.copyText.select();
  }
}

class VestaHomeWorkspace extends VestaHomeView {
  disconnectedCallback() {
    // A detached native capture may never receive compositionend. Keep the
    // committed draft, but never retain a half-composed input session on return.
    this.composing=false;
    if (this.input) this.input.value='';
    this.colorDialog?.close();
    if(this.transitionPicker) this.transitionPicker.open=false;
    super.disconnectedCallback();
  }
  build() {
    if (this.current) { this.updatePicker(); return; }
    this.setAttribute('workspace','');
    this.shadowRoot.innerHTML = `<style>${styles}</style>
      <header><button aria-label="Open Home Assistant sidebar" data-menu><ha-icon icon="mdi:menu"></ha-icon></button><h1>VestaHome Assistant</h1></header>
      <main><div class="target"><label>Board<select data-picker aria-label="Board"></select></label><label>Board finish<select data-finish aria-label="Board finish"><option>Black</option><option>White</option></select></label><span data-name></span><button data-reconnect>Reconnect</button></div>
      <section class="panel" aria-labelledby="current-heading"><div class="heading"><h2 id="current-heading">Current board</h2><span class="muted">Last observed · read-only</span></div><div class="board" data-current role="img" aria-describedby="read-health"></div><div class="foot"><span id="read-health" class="muted" data-health role="status" aria-atomic="true"></span><button data-refresh>Refresh</button></div></section>
      <section class="panel"><div class="heading"><h2>Preview</h2><span class="accent">Editable · not sent</span></div>
      <div class="edit"><div class="board" data-draft aria-hidden="true"></div><textarea class="capture" data-input aria-label="Editable preview board. Tap a cell and type. Arrow keys move; Backspace and Delete erase." aria-describedby="position" spellcheck="false" autocapitalize="characters" autocomplete="off"></textarea></div>
      <div class="tools"><label>Row<select data-row aria-label="Selected row"></select></label><label>Column<select data-column aria-label="Selected column"></select></label><button data-type>Type in selected cell</button><div class="history"><button data-undo>Undo</button><button data-redo>Redo</button></div></div>
      <div id="position" class="muted" aria-live="polite"></div><div data-error class="error" role="alert"></div>
      <div class="actions"><div data-transition-host></div><button data-send class="primary">Send board</button></div></section>
      <div class="notice muted" data-notice role="status" aria-atomic="true"></div></main>`;
    this.wireCommon();
    this.copyPreview = document.createElement('button');
    this.copyPreview.textContent='Copy Preview';
    this.shadowRoot.querySelector('[data-type]').after(this.copyPreview);
    this.copyPreview.onclick = event => this.copyBoard([...this.draft.cells],'Preview',event.currentTarget);
    this.buildTransitionPicker();
    this.buildAlignmentControls();
    this.shadowRoot.querySelector('[data-finish]').onchange = event => this.setAttribute('finish',event.target.value);
    this.picker = this.shadowRoot.querySelector('[data-picker]');
    this.updatePicker();
    this.picker.onchange = async () => {
      this.entryId = this.picker.value;
      this.name.textContent = this.capabilities.boards.find(b=>b.entry_id===this.entryId)?.name || '';
      this.session.notice = 'Target changed. Draft retained and not sent.';
      await this.session.connect(this._hass,this.entryId,this.values);
      this.update();
    };
    this.shadowRoot.querySelector('[data-menu]').onclick = () => this.dispatchEvent(new CustomEvent('hass-toggle-menu',{bubbles:true,composed:true}));
    this.input = this.shadowRoot.querySelector('[data-input]');
    this.shadowRoot.querySelector('[data-type]').onclick = () => this.input.focus();
    this.preview = this.shadowRoot.querySelector('[data-draft]');
    this.error = this.shadowRoot.querySelector('[data-error]');
    this.position = this.shadowRoot.querySelector('#position');
    this.row = this.shadowRoot.querySelector('[data-row]');
    this.column = this.shadowRoot.querySelector('[data-column]');
    for (const [select,count] of [[this.row,ROWS],[this.column,COLUMNS]]) for(let i=0;i<count;i++) select.add(new Option(String(i+1),String(i)));
    const selectCell = () => this.edit(()=>this.draft.select(Number(this.row.value)*COLUMNS+Number(this.column.value)));
    this.row.onchange = selectCell; this.column.onchange = selectCell;
    this.input.onclick = event => this.selectCellAt(event);
    this.input.oncontextmenu = event => { event.preventDefault(); if(event.clientX||event.clientY) this.selectCellAt(event); this.openColors(event); };
    this.input.oncopy = event => {
      if(!event.clipboardData) { event.preventDefault(); this.copyBoard([...this.draft.cells],'Preview',this.copyPreview); return; }
      event.preventDefault();
      event.clipboardData.setData('text/plain',boardText([...this.draft.cells],this.capabilities.display));
      this.copyNotice.textContent='Preview copied as plain text. Non-text tiles become spaces.';
    };
    this.buildColorPicker();
    this.input.addEventListener('compositionstart', () => { this.composing=true; });
    this.input.addEventListener('compositionend', () => { this.composing=false; this.flushInput(); });
    this.input.oninput = event => { if (!this.composing && !event.isComposing) this.flushInput(); };
    this.input.onpaste = event => { event.preventDefault(); this.edit(()=>this.draft.write(event.clipboardData.getData('text/plain'))); this.input.value=''; };
    this.input.onbeforeinput = event => {
      if (event.isComposing || this.composing) return;
      if (['deleteContentBackward','deleteContentForward'].includes(event.inputType)) { event.preventDefault(); this.edit(()=>this.draft.erase(event.inputType==='deleteContentBackward')); }
      if (event.inputType==='insertLineBreak') { event.preventDefault(); this.edit(()=>this.draft.nextRow()); }
      if (event.inputType==='historyUndo'||event.inputType==='historyRedo') { event.preventDefault(); this.edit(()=>this.draft.history(event.inputType==='historyRedo')); }
    };
    this.input.onkeydown = event => this.key(event);
    this.undo = this.shadowRoot.querySelector('[data-undo]'); this.redo = this.shadowRoot.querySelector('[data-redo]');
    this.undo.onclick = () => this.edit(()=>this.draft.history()); this.redo.onclick = () => this.edit(()=>this.draft.history(true));
    this.send = this.shadowRoot.querySelector('[data-send]');
    this.send.onclick = () => {
      if (!this.session.canSend) return;
      if (this.session.state.publish_status==='delivery_uncertain' && !window.confirm('Previous delivery is uncertain. Send this draft as a new attempt?')) return;
      this.session.send(this.draft,this.shadowRoot.querySelector('[data-strategy]').value);
    };
    this.update();
  }
  updatePicker() {
    if (!this.picker) return;
    this.picker.replaceChildren(...this.capabilities.boards.map(board=>new Option(board.name,board.entry_id)));
  }
  selectCellAt(event) {
    const rect=this.preview.getBoundingClientRect(), pad=parseFloat(getComputedStyle(this.preview).paddingLeft);
    const column=Math.max(0,Math.min(COLUMNS-1,Math.floor((event.clientX-rect.left-pad)/(rect.width-2*pad)*COLUMNS)));
    const row=Math.max(0,Math.min(ROWS-1,Math.floor((event.clientY-rect.top-pad)/(rect.height-2*pad)*ROWS)));
    this.edit(()=>this.draft.select(row*COLUMNS+column));
  }
  buildAlignmentControls() {
    const group=document.createElement('fieldset');group.className='alignment-controls';
    const legend=document.createElement('legend');legend.textContent='Alignment';group.append(legend);
    const buttons=document.createElement('div');
    const choices=[
      ['top','vertical','start','M4 4H20 M7 8H17 M7 12H17 M7 16H17'],
      ['middle','vertical','center','M4 12H20 M7 5H17 M7 19H17'],
      ['bottom','vertical','end','M4 20H20 M7 8H17 M7 12H17 M7 16H17'],
      ['left','horizontal','start','M4 5H20 M4 10H14 M4 15H20 M4 20H14'],
      ['center','horizontal','center','M4 5H20 M7 10H17 M4 15H20 M7 20H17'],
      ['right','horizontal','end','M4 5H20 M10 10H20 M4 15H20 M10 20H20'],
    ];
    for(const [name,axis,alignment,path] of choices) {
      const button=document.createElement('button');button.type='button';button.setAttribute('aria-label',`Align ${name}`);button.title=`Align ${name}`;
      const graphic=document.createElementNS('http://www.w3.org/2000/svg','svg');graphic.setAttribute('viewBox','0 0 24 24');graphic.setAttribute('aria-hidden','true');
      const shape=document.createElementNS('http://www.w3.org/2000/svg','path');shape.setAttribute('d',path);graphic.append(shape);button.append(graphic);
      button.onclick=()=>this.edit(()=>this.draft.align(axis,alignment));buttons.append(button);
    }
    group.append(buttons);this.transitionPicker.before(group);
  }
  buildColorPicker() {
    this.colorDialog=document.createElement('dialog');
    this.colorDialog.className='color-picker'; this.colorDialog.setAttribute('aria-label','Bit color');
    const heading=document.createElement('h2'); heading.textContent='Bit color'; this.colorDialog.append(heading);
    const choices=document.createElement('div'); choices.className='color-choices';
    for(const value of COLOR_VALUES) {
      const button=document.createElement('button'); button.type='button'; button.setAttribute('aria-label',value);
      const swatch=document.createElement('span'); swatch.className='cell color-swatch'; swatch.setAttribute('aria-hidden','true'); if(value!=='Blank') swatch.dataset.color=value;
      const label=document.createElement('span'); label.textContent=value;
      button.append(swatch,label); button.onclick=()=>{this.edit(()=>this.draft.paint(value));this.colorDialog.close();};
      choices.append(button);
    }
    choices.onkeydown=event=>this.navigateChoices(event,choices,3);
    this.colorDialog.append(choices);
    const close=document.createElement('button'); close.textContent='Cancel'; close.onclick=()=>this.colorDialog.close(); this.colorDialog.append(close);
    this.colorDialog.onclose=()=>{if(this.isConnected) this.input.focus();};
    this.shadowRoot.append(this.colorDialog);
  }
  openColors(event) {
    if(this.colorDialog.open) return;
    this.colorDialog.showModal();
    const bit=this.preview.children[Math.min(this.draft.caret,CELL_COUNT-1)].getBoundingClientRect();
    const rect=this.colorDialog.getBoundingClientRect();
    this.colorDialog.style.left=Math.max(12,Math.min(event?.clientX||bit.left,innerWidth-rect.width-12))+'px';
    this.colorDialog.style.top=Math.max(12,Math.min(event?.clientY||bit.bottom,innerHeight-rect.height-12))+'px';
    const value=this.draft.cells[this.draft.caret];
    const index=Math.max(0,COLOR_VALUES.indexOf(value));
    this.colorDialog.querySelectorAll('.color-choices button')[index].focus();
  }
  navigateChoices(event,container,columns=1) {
    const buttons=[...container.querySelectorAll('button')], index=buttons.indexOf(this.shadowRoot.activeElement);
    if(index<0) return;
    const offsets={ArrowLeft:-1,ArrowRight:1,ArrowUp:-columns,ArrowDown:columns};
    let next;
    if(event.key in offsets) next=(index+offsets[event.key]+buttons.length)%buttons.length;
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
    text.append(title,description); fragment.append(graphic,text);return fragment;
  }
  buildTransitionPicker() {
    const original=this.shadowRoot.querySelector('[data-transition-host]');
    this.strategy=document.createElement('input');this.strategy.type='hidden';this.strategy.dataset.strategy='';this.strategy.value=TRANSITIONS[0].value;
    this.transitionPicker=document.createElement('details');this.transitionPicker.className='transition-picker';
    const summary=document.createElement('summary');summary.setAttribute('aria-label','Transition');summary.append(this.transitionContent(TRANSITIONS[0]));
    const list=document.createElement('div');list.className='transition-options';list.setAttribute('role','group');list.setAttribute('aria-label','Transition choices');
    for(const choice of TRANSITIONS) {
      const button=document.createElement('button');button.type='button';button.dataset.value=choice.value;button.setAttribute('aria-pressed',String(choice.value===this.strategy.value));
      button.append(this.transitionContent(choice));button.onclick=()=>{
        this.strategy.value=choice.value;summary.replaceChildren(this.transitionContent(choice));
        for(const option of list.children) option.setAttribute('aria-pressed',String(option===button));
        this.transitionPicker.open=false;summary.focus();
      };list.append(button);
    }
    list.onkeydown=event=>this.navigateChoices(event,list);
    this.transitionPicker.onkeydown=event=>{if(event.key==='Escape'){event.preventDefault();this.transitionPicker.open=false;summary.focus();}};
    this.transitionPicker.onfocusout=event=>{if(!this.transitionPicker.contains(event.relatedTarget))this.transitionPicker.open=false;};
    this.transitionPicker.append(summary,list);original.replaceWith(this.transitionPicker,this.strategy);
    this.shadowRoot.addEventListener('pointerdown',event=>{if(!this.transitionPicker.contains(event.target))this.transitionPicker.open=false;});
  }
  flushInput() { const value=this.input.value; this.input.value=''; if(value) this.edit(()=>this.draft.write(value)); }
  edit(operation) {
    try { operation(); this.error.textContent=''; } catch(error) { this.error.textContent=error.message; }
    this.update();
  }
  key(event) {
    if (event.isComposing || this.composing) return;
    if(event.key==='ContextMenu'||(event.shiftKey&&event.key==='F10')) { event.preventDefault(); this.openColors(); return; }
    const movement = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-COLUMNS,ArrowDown:COLUMNS};
    if (event.key in movement) { event.preventDefault(); this.edit(()=>this.draft.move(movement[event.key])); }
    else if (event.key==='Backspace'||event.key==='Delete') { event.preventDefault(); this.edit(()=>this.draft.erase(event.key==='Backspace')); }
    else if (event.key==='Enter') { event.preventDefault(); this.edit(()=>this.draft.nextRow()); }
    else if ((event.ctrlKey||event.metaKey)&&['z','y'].includes(event.key.toLowerCase())) { event.preventDefault(); this.edit(()=>this.draft.history(event.shiftKey||event.key.toLowerCase()==='y')); }
  }
  update() {
    super.update();
    if (!this.preview || !this.draft) return;
    renderBoard(this.preview,this.draft.cells,this.capabilities.display,this.draft.caret);
    const caret=Math.min(CELL_COUNT-1,this.draft.caret);
    this.row.value=String(Math.floor(caret/COLUMNS)); this.column.value=String(caret%COLUMNS);
    setText(this.position,`Row ${Math.floor(caret/COLUMNS)+1}, column ${caret%COLUMNS+1}: ${this.draft.cells[caret]}. ${this.draft.caret===CELL_COUNT?'End of board.':''}`);
    this.setDisabled(this.undo,!this.draft.undoStack.length,'[data-type]'); this.setDisabled(this.redo,!this.draft.redoStack.length,'[data-type]');
    this.setDisabled(this.send,!this.session.canSend);
    this.setDisabled(this.picker,this.loading||this.session.busy);
  }
}

class VestaHomeCard extends VestaHomeView {
  setConfig(config) {
    if (!config || typeof config.entry_id!=='string' || !config.entry_id || !['Black','White'].includes(config.finish||'Black')) throw new Error('Set entry_id and optional Black/White finish.');
    this.config={entry_id:config.entry_id,finish:config.finish||'Black'};
    this.setAttribute('finish',this.config.finish);
    this.loadGeneration++; this.loading=false;
    this.session.disconnect();
    if(this.isConnected&&this._hass) this.load();
  }
  getCardSize() { return 4; }
  build() {
    if(this.current) return;
    this.shadowRoot.innerHTML=`<style>${styles}</style><ha-card><div class="card-shell"><div class="heading"><h2 data-name>Vestaboard</h2><span class="muted">Current board</span></div><div class="board" data-current role="img" aria-describedby="read-health"></div><div class="foot"><span id="read-health" class="muted" data-health role="status" aria-atomic="true"></span><button data-refresh>Refresh</button><a data-compose class="primary">Compose</a></div><button data-reconnect>Reconnect</button><div data-notice class="muted notice" role="status" aria-atomic="true"></div></div></ha-card>`;
    this.wireCommon(); this.compose=this.shadowRoot.querySelector('[data-compose]');
  }
}

if(!customElements.get('vestahome-workspace')) customElements.define('vestahome-workspace',VestaHomeWorkspace);
if(!customElements.get('vestahome-board-card')) customElements.define('vestahome-board-card',VestaHomeCard);
window.customCards ||= [];
if(!window.customCards.some(card=>card.type==='vestahome-board-card')) window.customCards.push({type:'vestahome-board-card',name:'VestaHome board',description:'Observed board and access to the direct-board workspace.'});
