import {VestaHomeView} from './board-view.js';
import {styles} from './styles.js';
import {boardDisplayName,boardIdentity,installBoardTargetPicker} from './board-identity.js';
import {UI_LABELS} from './board-labels.js';
import {dashboardCardStub,observeDashboardContext,retireDashboardCard} from './dashboard-handoff.js';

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
    this.boardPicker=installBoardTargetPicker(this.board,this._hass,{rows:this.boards.map(board=>({...board,id:board.entry_id})),label:UI_LABELS.WorkspaceBoardLabel});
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

if(!customElements.get('vestahome-board-card')) customElements.define('vestahome-board-card',VestaHomeCard);
if(!customElements.get('vestahome-board-card-editor')) customElements.define('vestahome-board-card-editor',VestaHomeCardEditor);
window.customCards ||= [];
if(!window.customCards.some(card=>card.type==='vestahome-board-card')) window.customCards.push({type:'vestahome-board-card',name:'VestaHome board',description:'Observed board and access to the direct-board workspace.',getEntitySuggestion:boardCardSuggestion});
