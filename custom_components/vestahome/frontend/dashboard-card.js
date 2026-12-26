import {VestaHomeView} from './board-view.js';
import {styles} from './styles.js';
import {boardDisplayName,boardIdentity,boardRoom,installBoardTargetPicker} from './board-identity.js';
import {UI_LABELS} from './board-labels.js';
import {dashboardCardStub,dashboardTargets,observeDashboardContext,readDashboardNote,retireDashboardCard} from './dashboard-handoff.js';
import {VIRTUAL_NOTE_WORKSPACE_TARGET_ID,noteBoardIdentity} from './note-board-settings.js';
import {NOTE_ROWS,NOTE_COLUMNS} from './editor.js';
import {renderNotePreview} from './board-renderer.js';
import {watchRefresh} from './refresh-subscription.js';
import {friendlyDateTime} from './date-display.js';

const BOARD_CARD_TYPE='custom:vestahome-board-card';

function boardCardSuggestion(hass,entityId) {
  if(hass.user?.is_admin!==true)return null;
  const entity=hass.entities?.[entityId];
  if(entity?.platform!=='vestahome'||entity.translation_key!=='connection'||!entityId.startsWith('binary_sensor.')||
    hass.states?.[entityId]?.attributes?.vestahome_visible!==true)return null;
  const identifiers=hass.devices?.[entity.device_id]?.identifiers;
  const entries=identifiers?.filter(([domain])=>domain==='vestahome')??[];
  return entries.length===1&&entries[0][1]?{config:{type:BOARD_CARD_TYPE,entry_id:entries[0][1]}}:null;
}

export class VestaHomeCardEditor extends HTMLElement {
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
  disconnectedCallback() {
    this.retireBoards();
    this.board?.disposeAreaPicker?.(); this.boardPicker?.remove(); this.boardPicker=null;
  }
  retireBoards() {
    this.boardWatch?.stop();
    this.noteBoardWatch?.stop();
    this.boardWatch=null;
    this.noteBoardWatch=null;
    this.boardRead=null;
    this.noteChoiceRead=null;
  }
  set hass(value) {
    observeDashboardContext(value);
    const previous=this._hass;
    const changed=previous?.connection!==value.connection||previous?.user?.id!==value.user?.id||
      previous?.user?.is_admin!==value.user?.is_admin;
    this._hass=value;
    if(this.config?.entry_id)retireDashboardCard();
    if(changed&&this.isConnected){this.retireBoards();this.loadBoards(value);}
    else if(this.isConnected&&(previous?.devices!==value.devices||previous?.areas!==value.areas))this.render();
  }
  async loadBoards(hass) {
    const read=this.boardRead={};
    this.noteChoiceRead=null;
    this.boards=[];
    this.status.textContent=UI_LABELS.LoadingBoards;
    this.render();
    try {
      const result=await hass.callWS({type:'vestahome/capabilities'});
      if(this.boardRead!==read)return;
      this.capabilities=result;
      if(result.observation_version===1){
        this.boardWatch??=watchRefresh(this,{
          scope:'boards',
          read:()=>this.loadBoards(this._hass),
          invalidated:()=>this.clearBoardChoices(UI_LABELS.LoadingBoards),
          closed:()=>this.clearBoardChoices('Could not load Vestaboards.'),
        });
        this.noteBoardWatch??=watchRefresh(this,{
          scope:'note_current',
          read:()=>this.refreshNoteChoice(this._hass),
          blocked:()=>Boolean(this.boardRead),
          invalidated:()=>{this.noteChoiceRead={};},
          closed:()=>{this.noteChoiceRead=null;this.showNoteChoice(null);},
        });
        if(this.boardRead!==read)return;
      }
      this.boards=dashboardTargets(result,hass);
      this.status.textContent=this.boards.length?'':'No configured boards are available.';
      this.render();
      if(hass.user?.is_admin===true)await this.refreshNoteChoice(hass);
    } catch {
      if(this.boardRead!==read)return;
      this.status.textContent='Could not load Vestaboards.';
      this.render();
    } finally {
      if(this.boardRead===read){
        this.boardRead=null;
        this.noteBoardWatch?.poke();
      }
    }
  }
  async refreshNoteChoice(hass){
    const read=this.noteChoiceRead={};
    const note=await readDashboardNote(hass,new Set(this.capabilities.logical_values)).catch(()=>null);
    if(this.noteChoiceRead!==read)return;
    this.noteChoiceRead=null;
    this.showNoteChoice(note);
  }
  showNoteChoice(note){
    const previous=this.boards.find(board=>board.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    const current=note?noteBoardIdentity(note):null;
    if(previous?.appearance===current?.appearance&&previous?.area_id===current?.area_id&&previous?.name===current?.name)return;
    this.boards=this.boards.filter(board=>board.entry_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    if(current)this.boards.push(current);
    this.status.textContent=this.boards.length?'':'No configured boards are available.';
    this.render();
  }
  clearBoardChoices(status) {
    this.boardRead=null;
    this.noteChoiceRead=null;
    this.boards=[];
    this.status.textContent=status;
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
    if(key==='entry_id'&&value===VIRTUAL_NOTE_WORKSPACE_TARGET_ID&&this.noteChoiceRead){this.render();return;}
    if(key==='entry_id'&&!this.boards.some(board=>board.entry_id===value))return;
    const config={...this.config,type:BOARD_CARD_TYPE};
    if(value)config[key]=value;else delete config[key];
    this.setConfig(config);
    this.dispatchEvent(new CustomEvent('config-changed',{detail:{config},bubbles:true,composed:true}));
  }
}

export class VestaHomeCard extends VestaHomeView {
  static getConfigElement() { return document.createElement('vestahome-board-card-editor'); }
  static getStubConfig(hass) { return dashboardCardStub(hass); }
  get isVirtualNoteCard(){return this.config?.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID;}
  get physicalNoteTarget(){
    return dashboardTargets(this.capabilities,this.hass)
      .find(board=>board.product==='Note'&&board.entry_id===this.config?.entry_id);
  }
  setConfig(config) {
    if (!config || typeof config.entry_id!=='string' || !config.entry_id) throw new Error('Select a Vestaboard in the card editor.');
    this.retireNoteCard();
    this.retireBoardEligibility();
    if(this.cardProduct==='Note')this.clearBoardCard(this.capabilities);
    this.config={entry_id:config.entry_id};
    this.cardProduct=null;
    this.legacyFinish='Black';
    this.applyBoardAppearance();
    this.stopCurrentMotion();this.startCurrentMotion();
    this.loadGeneration++; this.loading=false;
    this.session.disconnect();
    if(this.isConnected&&this._hass) this.load();
  }
  resolveStartupTarget(capabilities,requested){
    if(this.isVirtualNoteCard)return noteBoardIdentity(this.noteSnapshot);
    const entry=dashboardTargets(capabilities,this.hass).find(board=>board.entry_id===requested);
    if(entry)this.cardProduct=entry.product??'Flagship';
    return entry;
  }
  syncBoardHeading(){
    if(this.cardProduct==='Note'||this.isVirtualNoteCard)this.update();
    else super.syncBoardHeading();
  }
  async load(recoveredCapabilities){
    await super.load(recoveredCapabilities);
    if(!this.isConnected||this.isVirtualNoteCard||!this.config||this.capabilities?.observation_version!==1)return;
    this.boardEligibility??=watchRefresh(this,{
      scope:'boards',
      read:()=>this.refreshBoardEligibility(),
      invalidated:()=>{this.boardEligibilityRevision=(this.boardEligibilityRevision??0)+1;},
      closed:()=>this.clearBoardCard(this.capabilities),
    });
  }
  async refreshBoardEligibility(){
    const generation=this.loadGeneration,hass=this.hass,entryId=this.config?.entry_id;
    const revision=this.boardEligibilityRevision;
    const result=await hass.callWS({type:'vestahome/capabilities'});
    if(!this.isConnected||generation!==this.loadGeneration||revision!==this.boardEligibilityRevision||
      hass.connection!==this.hass?.connection||hass.user?.id!==this.hass?.user?.id||
      hass.user?.is_admin!==this.hass?.user?.is_admin||entryId!==this.config?.entry_id)return;
    const selectable=dashboardTargets(result,hass).find(board=>board.entry_id===entryId);
    const displayed=dashboardTargets(this.capabilities,hass).find(board=>board.entry_id===entryId);
    if(displayed&&!selectable){
      this.clearBoardCard(result);
    }else if(selectable&&(!displayed||displayed.product!==selectable.product)){
      await this.load(result);
    }else if(displayed&&selectable){
      this.capabilities={...this.capabilities,boards:result.boards,note_boards:result.note_boards};
      this.applyBoardAppearance();
      this.syncBoardHeading();
    }
  }
  clearBoardCard(capabilities){
    if(this.isVirtualNoteCard||!capabilities)return;
    this.boardEligibilityRevision=(this.boardEligibilityRevision??0)+1;
    const stillEligible=board=>board.entry_id!==this.config?.entry_id;
    this.capabilities={...capabilities,boards:capabilities.boards.filter(stillEligible),
      note_boards:capabilities.note_boards?.filter(stillEligible)};
    this.stopCurrentMotion();
    this.session.disconnect();
    this.session.setNotice('The selected Vestaboard is hidden or unavailable.',true);
    this.update();
  }
  retireBoardEligibility(){
    this.boardEligibility?.stop();
    this.boardEligibility=null;
    this.boardEligibilityRevision=(this.boardEligibilityRevision??0)+1;
  }
  connectStartupBoard(entry){
    if(!this.isVirtualNoteCard){
      if(entry?.product!=='Note')return super.connectStartupBoard(entry);
      this.stopCurrentMotion();
      return this.session.connect(this.hass,entry.entry_id,this.values,{product:'Note'});
    }
    this.stopCurrentMotion();
    this.session.disconnect();
    if(this.hass.user?.is_admin!==true)return;
    this.noteWatch??=watchRefresh(this,{
      scope:'note_current',
      read:()=>this.refreshNoteCard(),
      blocked:()=>Boolean(this.noteRead),
      retryDelay:250,
      invalidated:()=>{if(this.noteRead)this.noteRead.retired=true;},
      closed:()=>this.clearNoteCard(),
    });
    return this.refreshNoteCard();
  }
  clearNoteCard(){
    this.noteRead=null;
    this.noteSnapshot=null;
    if(this.isVirtualNoteCard)this.update();
  }
  retireNoteCard(){
    this.noteWatch?.stop();
    this.noteWatch=null;
    this.clearNoteCard();
  }
  retireConnectionViews(){
    this.retireNoteCard();
    this.retireBoardEligibility();
    if(this.cardProduct==='Note')this.clearBoardCard(this.capabilities);
    super.retireConnectionViews();
  }
  async refreshNoteCard(){
    const hass=this.hass;
    if(!this.isConnected||!this.isVirtualNoteCard||hass?.user?.is_admin!==true||
      hass.connection?.connected===false||this.noteRead)return false;
    const read=this.noteRead={},generation=this.loadGeneration;
    const current=()=>this.noteRead===read&&!read.retired&&generation===this.loadGeneration&&this.isConnected&&
      this.isVirtualNoteCard&&this.hass?.connection===hass.connection&&this.hass.user?.id===hass.user.id&&
      this.hass.user?.is_admin===true&&this.hass.connection.connected!==false;
    this.update();
    try{
      const value=await readDashboardNote(hass,this.values);
      if(!current())return false;
      this.noteSnapshot=value;
    }catch(error){
      if(current()&&['unauthorized','not_found','forbidden'].includes(error?.code))this.noteSnapshot=null;
      return false;
    }
    finally{
      if(this.noteRead===read){this.noteRead=null;this.update();this.noteWatch?.poke();}
    }
    return true;
  }
  update(){
    if(!this.isVirtualNoteCard){
      if(this.cardProduct==='Note'){this.updatePhysicalNote();return;}
      if(this.compose)this.compose.hidden=!dashboardTargets(this.capabilities,this.hass).some(board=>board.entry_id===this.config?.entry_id);
      super.update();
      if(this.compose?.hidden&&this.refresh)this.refresh.disabled=true;
      return;
    }
    if(!this.current||!this.capabilities)return;
    const visible=this.hass?.user?.is_admin===true&&this.hass.connection?.connected!==false;
    const snapshot=visible?this.noteSnapshot:null;
    this.paintNoteCard(noteBoardIdentity(snapshot),snapshot?.bits);
    this.health.textContent=!visible?'Note is unavailable.':this.noteRead&&!snapshot?'Checking Note…':
      !snapshot?'Note is hidden or unavailable.':'';
    this.notice.textContent='';
    this.refresh.disabled=!visible||this.loading||Boolean(this.noteRead);
    this.compose.hidden=!snapshot;
    this.compose.href=`/vestahome?entry_id=${encodeURIComponent(VIRTUAL_NOTE_WORKSPACE_TARGET_ID)}`;
  }
  updatePhysicalNote(){
    if(!this.current||!this.capabilities)return;
    const target=this.physicalNoteTarget;
    const session=this.session;
    const state=target&&this.hass?.connection?.connected!==false
      &&session.product==='Note'&&session.entryId===target.entry_id?session.state:null;
    this.paintNoteCard(target,state?.current.bits.flat());
    this.health.textContent=!target?'The selected Vestaboard is hidden or unavailable.':!state?'Note is unavailable.':
      !session.ready?'Reconnecting · last observed board':state.stale?'Last read failed · stale':
      `Last read: ${state.last_observed_at?friendlyDateTime(state.last_observed_at):'unknown'}`;
    this.notice.textContent=target&&this.session.noticeIsError?this.session.notice:'';
    this.updateLiveBoardAction();
    if(!target)this.refresh.disabled=true;
    this.compose.hidden=!state;
    this.compose.href=target?`/vestahome?entry_id=${encodeURIComponent(target.entry_id)}`:'';
  }
  paintNoteCard(board,bits){
    const name=board?boardDisplayName(board,this.hass):'Vestaboard Note';
    this.name.textContent=name;
    this.current.dataset.finish=board?.appearance??'Black';
    this.cardRoom.replaceChildren(...(board&&(!board.virtual||board.area_id)?[boardRoom(board,this.hass)]:[]));
    renderNotePreview(this.current,bits??Array(NOTE_ROWS*NOTE_COLUMNS).fill('Blank'),this.capabilities.display,name);
  }
  getCardSize() { return 4; }
  build() {
    if(this.current) return;
    this.shadowRoot.innerHTML=`<style>${styles}</style><ha-card><div class="card-shell"><div class="heading"><h2 data-name>Vestaboard</h2><span class="card-room muted" data-card-room></span></div><div class="board" data-current role="img" aria-describedby="read-health"></div><div class="foot"><span id="read-health" class="muted" data-health role="status" aria-atomic="true"></span><div class="card-board-actions"><a data-compose class="primary">compose</a><nav class="board-action-rail" aria-label="Live board actions"><button data-refresh title="refresh" aria-label="refresh"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 4v6h-6M20 10a8 8 0 1 0 0 5"/></svg></button></nav></div></div><div data-notice class="muted notice" role="status" aria-atomic="true"></div></div></ha-card>`;
    this.wireCommon(); this.compose=this.shadowRoot.querySelector('[data-compose]');
    const refresh=this.refresh.onclick;
    this.refresh.onclick=()=>{
      if(!this.isVirtualNoteCard)return refresh();
      if(!this.capabilities)return this.load();
      this.noteWatch?.resume();
      return this.refreshNoteCard();
    };
  }
}

if(!customElements.get('vestahome-board-card')) customElements.define('vestahome-board-card',VestaHomeCard);
if(!customElements.get('vestahome-board-card-editor')) customElements.define('vestahome-board-card-editor',VestaHomeCardEditor);
window.customCards ||= [];
if(!window.customCards.some(card=>card.type==='vestahome-board-card')) window.customCards.push({type:'vestahome-board-card',name:'VestaHome board',description:'Observed board and access to the direct-board workspace.',getEntitySuggestion:boardCardSuggestion});
