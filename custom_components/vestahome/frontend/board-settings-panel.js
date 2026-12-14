import {BOARD_SETTINGS_TEXT as B} from './settings-text.js';
import {UI_LABELS,BOARD_LABELS} from './board-labels.js';
import {BoardSettingsClient,BOARD_POLL_INTERVAL,boardSettingsFailureCode} from './board-settings-client.js';
import {editButton,trashButton} from './library-icons.js';
import {actionIcon} from './action-icons.js';
import {BOARD_TEXT as T} from './board-management-text.js';
import {BoardNativeActions} from './board-native-actions.js';
import {boardDetailsEditor,validateBoardDetails,setBoardFieldError} from './board-details-editor.js';
import {dialogChrome,syncDialogChrome,savedFeedback,confirmDialogOnEnter} from './dialog-chrome.js';
import {boardFeedback} from './board-feedback.js';
import {NativeBoardMetadataSync,changedNativeBoards} from './native-board-metadata-sync.js';
import {boardIdentity,boardDisplayName,boardRoom,visibleConfiguredTargets} from './board-identity.js';
import {buttonFamily} from './button-families.js';
import {VIRTUAL_NOTE_DISPLAY_NAME,VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,NoteBoardSettings} from './note-board-settings.js';
import {renderNotePreview} from './board-renderer.js';
import {ROWS,COLUMNS,NOTE_ROWS,NOTE_COLUMNS} from './editor.js';
import {installTabNavigation} from './tab-theme.js';

const NOT_CONFIRMED=B.boardSettingsWereNotConfirmedRefreshBoard;
// Decorative identity only, never an outbound draft. Match WPF's explicit overflow marker.
export function boardIdentityPreview(name,location,glyphs={},product='Flagship'){
  const rows=product==='Note'?NOTE_ROWS:ROWS,columns=product==='Note'?NOTE_COLUMNS:COLUMNS;
  const bits=Array(rows*columns).fill('Blank'),title=[...name.trim().toUpperCase()];
  const label=`LOCATION: ${location}`.trim().toUpperCase();
  const compact=product==='Note'&&title.length>columns&&[...label].length>columns;
  const area=[...(compact?location.trim().toUpperCase():label)];
  const areaRows=compact?1:Math.min(2,Math.max(1,Math.ceil(area.length/columns))),nameRows=Math.min(rows-areaRows,Math.max(1,Math.ceil(title.length/columns)));
  const lines=(text,start,count,center)=>{
    const capacity=count*columns,label=text.length>capacity?[...text.slice(0,capacity-3),'.','.','.']:text;
    for(let row=0;row<count;row++){
      const segment=label.slice(row*columns,(row+1)*columns),offset=(start+row)*columns+(center?Math.floor((columns-segment.length)/2):0);
      segment.forEach((character,index)=>{bits[offset+index]=glyphs[character]??glyphs['?']??'Blank';});
    }
  };
  const wordBreak=title.slice(0,columns+1).lastIndexOf(' ');
  if(compact&&wordBreak>0&&title.length-wordBreak-1<=columns){
    lines(title.slice(0,wordBreak),0,1,true);
    lines(title.slice(wordBreak+1),1,1,true);
  }else lines(title,Math.floor((rows-areaRows-nameRows)/2),nameRows,true);
  lines(area,rows-areaRows,areaRows,false);return bits;
}
export class BoardSettingsPanel {
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.client=new BoardSettingsClient(()=>this.workspace.hass);this.native=new BoardNativeActions(this);this.fields=new Map();
    this.host=settings.q('[data-board-settings]');this.generation=0;this.busy=false;this.snapshot=null;this.inputs=new Map();
    this.note=new NoteBoardSettings(()=>this.workspace.hass,
      ()=>this.settings.dialog.open&&this.settings.pageName==='boards'&&this.workspace.isConnected,()=>this.drawRows({retainEditor:true}));
    this.host.innerHTML=`<form><div class="library-tab-strip" data-board-tabs><button type="button" data-board-kind="physical">Physical</button><button type="button" data-board-kind="virtual">Virtual</button></div><div data-board-recovery></div><div data-board-rows class="settings-board-list"></div><label class="settings-accessible-help">${UI_LABELS.StartupBoard}<select data-preferred tabindex="-1"></select></label><p data-board-missing-default class="muted" hidden></p>
      <p data-board-error class="error" role="alert"></p><p data-board-status role="status"></p>
      <footer><button type="button" data-board-refresh>${UI_LABELS.DiagnosticsRefresh}</button><button type="button" data-board-cancel>${UI_LABELS.Cancel}</button><button type="submit" data-board-save class="primary">${UI_LABELS.Save}</button></footer></form>`;
    this.q('form').onsubmit=event=>{event.preventDefault();this.save();};
    this.boardKind='physical';
    const tabs=this.q('[data-board-tabs]');
    this.boardTabs=installTabNavigation(tabs,'button',tab=>tab.dataset.boardKind===this.boardKind,UI_LABELS.SettingsVestaboards,()=>this.q('[data-board-rows]'));
    for(const tab of tabs.querySelectorAll('button'))tab.onclick=()=>this.showBoardKind(tab.dataset.boardKind);
    this.q('form').oninput=()=>{this.q('[data-board-status]').textContent='';this.q('[data-board-error]').textContent=this.client.uncertain?NOT_CONFIRMED:'';};
    this.q('[data-board-refresh]').onclick=()=>this.open();this.q('[data-board-cancel]').onclick=()=>settings.close();
    this.q('[data-board-add]').onclick=()=>this.native.begin();
    this.q('[data-board-add]').classList.add('primary');this.q('[data-board-add]').dataset.buttonFamily='Primary';
    this.host.addEventListener('keydown',event=>{if(event.key==='Escape'&&this.editing){event.preventDefault();event.stopPropagation();if(!this.busy)this.cancelEditor();}});
    this.metadata=new NativeBoardMetadataSync(()=>this.workspace.hass);this.lock();
  }
  q(selector){return this.host.querySelector(selector)||this.settings.q(selector);}
  showBoardKind(kind){
    if(this.boardKind!==kind){
      this.boardKind=kind;
      this.q('[data-board-rows]').scrollTop=0;
    }
    this.syncBoardKind();
  }
  syncBoardKind(){
    for(const row of this.q('[data-board-rows]').children)
      if(row.dataset.boardKind)row.hidden=row.dataset.boardKind!==(this.boardKind??'physical');
    this.boardTabs?.sync();
  }
  active(generation,connection){return generation===this.generation&&this.settings.dialog.open&&this.workspace.isConnected&&connection===this.workspace.hass?.connection;}
  close(){this.note?.close();this.workspace.initialRoomSetup?.unmount();this.metadata?.close();this.generation++;this.client.invalidate();this.native?.close();this.editorDialog?.close();this.editorDialog?.remove();this.editorDialog=null;this.confirmDialog?.close();this.confirmDialog?.remove();this.confirmDialog=null;this.snapshot=null;this.editing=null;this.inputs.clear();this.fields?.clear();this.q('[data-board-recovery]')?.replaceChildren();this.q('[data-board-rows]').replaceChildren();this.q('[data-preferred]').replaceChildren();this.q('[data-board-error]').textContent='';this.q('[data-board-status]').textContent='';}
  lock(){
    const disabled=this.busy||this.native?.busy||!this.snapshot;
    for(const input of this.inputs.values())input.disabled=disabled||Boolean(this.snapshot?.recovery);
    for(const fields of this.fields?.values()||[])for(const [name,input] of Object.entries(fields))input.disabled=disabled||Boolean(this.snapshot?.recovery)||(name==='area'&&input.dataset.unavailable==='true');
    for(const button of this.host.querySelectorAll('[data-board-row-action]')){
      const noteSetting=button.dataset.noteSetting;
      button.disabled=noteSetting&&noteSetting!=='favorite'
        ?this.busy||this.note.busy||button.dataset.boardUnavailable==='true'
        :disabled||this.client.uncertain||Boolean(this.snapshot?.recovery)||button.dataset.boardUnavailable==='true';
    }
    for(const fields of this.fields?.values()||[])fields.area?.syncAreaPicker?.();
    this.q('[data-preferred]').disabled=disabled||Boolean(this.snapshot?.recovery);
    this.q('[data-board-save]').disabled=disabled||this.client.uncertain;
    this.q('[data-board-save]').title=this.busy?B.waitForTheCurrentSettingsRequest:!this.snapshot||this.client.uncertain?B.refreshBoardSettingsBeforeSaving:B.saveBoardSettingsInHomeAssistant;
    const draftBlocksRefresh=this.dirty()&&!this.client.uncertain&&!this.note?.needsRefresh;
    this.q('[data-board-refresh]').disabled=this.busy||draftBlocksRefresh;this.q('[data-board-refresh]').title=draftBlocksRefresh?BOARD_LABELS.RefreshNeedsSavedDraft:UI_LABELS.DiagnosticsRefresh;
    this.readRetry?.sync();
    if(this.editorDialog){const cancel=this.editorDialog.querySelector('[data-editor-cancel]');if(cancel)cancel.disabled=this.busy||this.editorDialog.dataset.boardId===VIRTUAL_NOTE_WORKSPACE_TARGET_ID&&this.note.busy;syncDialogChrome(this.editorDialog,'[data-editor-cancel]');}
    const add=this.q('[data-board-add]');if(add){add.disabled=disabled||this.client.uncertain;add.title=this.dirty()?T.saveFirst:T.add;}
    for(const button of this.host.querySelectorAll('[data-board-recover]'))button.disabled=disabled||(button.dataset.boardRecover==='finish'&&!this.snapshot?.recovery?.can_finish);
  }
  open(options={}){
    const work=this.load(options,this.readWork);
    this.readWork=work;
    return work;
  }
  async focusNoteCard(){
    const read=this.readWork;
    const host=this.q('[data-board-rows]');
    const root=host.getRootNode();
    const focus=root.activeElement;
    await read;
    if(read!==this.readWork||!this.note.current(this.note.owner)||!this.note.snapshot||root.activeElement!==focus)return false;
    const card=[...host.children].find(row=>row.dataset.boardId===VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    if(!card)return false;
    this.showBoardKind('virtual');
    this.selectBoard(VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    card.focus();
    return true;
  }
  async load({synchronize=false,entryId=null,previousEntries=[]}={},previous){
    const noteOnly=!synchronize&&!this.client.uncertain&&this.dirty();
    if(noteOnly&&!this.note?.needsRefresh){this.q('[data-board-status]').textContent=BOARD_LABELS.RefreshNeedsSavedDraft;this.lock();return;}
    const generation=++this.generation,connection=this.workspace.hass?.connection;
    const feedback=this.q('[data-board-error]');
    this.busy=true;
    if(!noteOnly){this.snapshot=null;feedback.textContent='';delete feedback.dataset.readFailure;this.q('[data-board-status]').textContent='';}
    this.lock();
    try{
      // Let a superseded request or Note save release the Settings lease.
      if(previous)await previous.catch(()=>{});
      if(this.note?.pending)await this.note.pending.catch(()=>{});
      if(!this.active(generation,connection)||this.settings.pageName!=='boards')return;
      if(!noteOnly){
        try{
          const {boards:value,note}=await this.client.readWorkspace();
          if(!this.active(generation,connection))return;
          if(synchronize&&value.version===2){
            const boards=value.boards.filter(row=>entryId?row.entry_id===entryId:!previousEntries.includes(row.entry_id));
            await this.metadata.synchronize({...value,boards},()=>{
              if(!this.active(generation,connection))throw new Error('Board settings changed.');
            });
          }
          if(!this.active(generation,connection))return;
          this.adopt(value);
          if(synchronize){
            const registered=value.boards.find(row=>row.product==='Note'
              &&(entryId?row.entry_id===entryId:!previousEntries.includes(row.entry_id)));
            if(registered)this.selectBoard(registered.entry_id);
          }
          await this.note?.refresh(this.workspace.values,note??null);
        }catch(error){
          if(!this.active(generation,connection))return;
          this.snapshot=null;
          const code=boardSettingsFailureCode(error?.code);
          feedback.dataset.readFailure=code;
          feedback.textContent=T.readFailed[code]??NOT_CONFIRMED;
          if(code!=='unauthorized'&&code!=='board_settings_changed'&&this.settings.pageName==='boards')
            await this.note?.refresh(this.workspace.values);
        }
      }
      if(noteOnly&&this.active(generation,connection)&&this.settings.pageName==='boards')await this.note?.refresh(this.workspace.values);
    }
    finally{if(generation===this.generation){this.busy=false;this.lock();}}
  }
  adopt(value){
    this.snapshot=value;this.editing=null;this.inputs.clear();this.fields=new Map();
    for(const board of value.boards){
      const input=document.createElement('select');
      input.append(new Option(UI_LABELS.ColorBlack,'Black'),new Option(UI_LABELS.ColorWhite,'White'));
      input.value=board.appearance??this.settings.current.finish;input.setAttribute('aria-label',`${boardDisplayName(board)} · ${T.appearance}`);
      this.inputs.set(board.entry_id,input);
      if(value.version===2){
        const name=document.createElement('input'),area=document.createElement('select'),polling=document.createElement('input');name.type='text';name.maxLength=256;name.value=boardDisplayName(board);name.required=true;name.readOnly=board.virtual;
        area.append(new Option(T.noArea,''),...value.areas.map(row=>new Option(row.name,row.area_id)));if(board.area_id&&!value.areas.some(row=>row.area_id===board.area_id))area.append(new Option(B.unavailableArea,board.area_id));area.value=board.area_id??'';area.dataset.unavailable=String(board.device_id===null);area.title=board.device_id===null?T.noDevice:T.area;
        const origin=document.createElement('input');origin.type='text';origin.value=board.origin||'';origin.maxLength=2048;origin.title=T.networkAddressHelp;origin.setAttribute('aria-label',T.origin);polling.type='checkbox';polling.checked=board.polling;this.fields.set(board.entry_id,{name,area,polling,origin,bit:{value:board.special_bit||'Heart'}});
        if(!board.virtual){
          const interval=document.createElement('input');interval.type='number';interval.inputMode='numeric';interval.min=String(BOARD_POLL_INTERVAL.minimum);interval.max=String(BOARD_POLL_INTERVAL.maximum);interval.step='1';interval.required=true;
          interval.defaultValue=String(board.poll_interval_minutes??BOARD_POLL_INTERVAL.initial);interval.value=interval.defaultValue;
          this.fields.get(board.entry_id).pollInterval=interval;
        }
      }
    }
    const options=[new Option(B.noPreferredBoard,''),...value.boards.filter(board=>board.visible!==false).map(board=>new Option(this.displayName(board)+(board.available?'':' · Unavailable'),board.entry_id))];
    options.push(new Option(this.displayName(this.noteIdentity(this.note?.snapshot)),VIRTUAL_NOTE_STARTUP_ENTRY_ID));
    if(value.preferred_entry_id&&value.preferred_entry_id!==VIRTUAL_NOTE_STARTUP_ENTRY_ID&&!value.boards.some(board=>board.entry_id===value.preferred_entry_id))options.push(new Option(B.unavailableBoardNotConfigured,value.preferred_entry_id));
    this.q('[data-preferred]').replaceChildren(...options);this.q('[data-preferred]').value=value.preferred_entry_id??'';
    this.draw();
    this.drawRecovery();
    if(!value.recovery){this.workspace.boardSettings=value;this.updateMetadata(value);this.workspace.applyBoardAppearance?.();this.workspace.update();this.workspace.renderPreview?.();}
  }
  thumbnail(appearance,board=null,label=null,sample=false){
    const visual=document.createElement('div');visual.className='board settings-board-thumbnail';visual.dataset.finish=appearance;visual.setAttribute('aria-hidden','true');
    const area=this.snapshot?.areas?.find(area=>area.area_id===board?.area_id)?.name||(board?.area_id?B.unavailableArea:'');
    if(board?.product==='Note'){
      const glyphs=this.workspace.capabilities.glyphs||this.workspace.draft?.glyphs||{};
      const bits=sample?Array(NOTE_ROWS*NOTE_COLUMNS).fill('Blank'):boardIdentityPreview(this.displayName(board),area,glyphs,'Note');
      renderNotePreview(visual,bits,this.workspace.capabilities.display);
      return visual;
    }
    const glyphs=this.workspace.capabilities.glyphs||this.workspace.draft?.glyphs||{},bits=board?boardIdentityPreview(this.displayName(board),area,glyphs):Array(132).fill('Blank');
    if(label){const text=[...label.toUpperCase()],start=sample?7+Math.floor((7-text.length)/2):66+Math.floor((22-text.length)/2);text.forEach((character,index)=>{bits[start+index]=glyphs[character]??'Blank';});}
    if(sample)visual.dataset.appearanceSample='true';
    this.workspace.libraryPanel.renderer(visual,bits,this.workspace.capabilities.display);
    return visual;
  }
  cancelEditor(){
    if(this.editorDialog?.dataset.boardId===VIRTUAL_NOTE_WORKSPACE_TARGET_ID){
      this.editorDialog.close();this.editorDialog.remove();this.editorDialog=null;
      this.q('[data-board-rows]').querySelector('[data-board-id="'+VIRTUAL_NOTE_WORKSPACE_TARGET_ID+'"] .edit-button')?.focus();
      return;
    }
    const board=this.snapshot?.boards.find(row=>row.entry_id===this.editing);
    if(board)this.inputs.get(board.entry_id).value=board.appearance??this.settings.current.finish;
    const fields=this.fields?.get(board?.entry_id);if(fields){fields.name.value=boardDisplayName(board);fields.area.value=board.area_id??'';fields.polling.checked=board.polling;if(fields.pollInterval)fields.pollInterval.value=fields.pollInterval.defaultValue;if(fields.origin)fields.origin.value=board.origin||'';if(fields.bit)fields.bit.value=board.special_bit||'Heart';}
    this.editing=null;this.draw();
  }
  selectBoard(identity){
    this.selectedBoardId=identity;
    for(const row of this.q('[data-board-rows]').children){const selected=row.dataset.boardId===identity;row.dataset.selected=String(selected);row.setAttribute('aria-current',String(selected));}
  }
  closeNoteSettings(){
    this.note.close();this.drawRows({retainEditor:true});
  }
  boardCard(id,title){
    const row=document.createElement('section'),identity=document.createElement('div'),name=document.createElement('strong'),actions=document.createElement('div');
    row.className='settings-board-card';row.dataset.boardId=id;row.dataset.selected=String(this.selectedBoardId===id);
    row.tabIndex=0;row.setAttribute('role','group');row.setAttribute('aria-label',title);row.setAttribute('aria-current',row.dataset.selected);
    row.onclick=row.onfocusin=()=>this.selectBoard(id);
    row.onkeydown=event=>{if(event.target===row&&['Enter',' '].includes(event.key)){event.preventDefault();this.selectBoard(id);}};
    identity.className='settings-board-identity';name.textContent=title;identity.append(name);
    actions.className='settings-board-actions';
    const action=(label,run)=>{
      const button=document.createElement('button');button.type='button';button.dataset.boardRowAction='';
      button.title=label;button.setAttribute('aria-label',label+' — '+title);button.onclick=run;actions.append(button);return button;
    };
    return {row,identity,actions,action};
  }
  visibilityButton(action,visible,run){
    const label=visible?'hide':'show',button=action(label,run);
    button.classList.add('settings-board-visibility');
    button.innerHTML=actionIcon(visible?'eye':'eyeOff');button.dataset.buttonFamily='Secondary';return button;
  }
  markHiddenPreview(visual,visible){
    if(visible!==false)return;
    visual.dataset.hiddenPreview='true';
    const mark=document.createElement('span');mark.className='settings-hidden-board-mark';
    mark.innerHTML=actionIcon('eyeOff');visual.append(mark);
  }
  favoriteButton(action,label,favorite,visible,run){
    const button=action(label,run);
    button.className='settings-board-default';button.dataset.boardUnavailable=String(!visible);
    button.setAttribute('aria-pressed',String(favorite));
    button.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z"/></svg>';
    return button;
  }
  toggleStartupBoard(entryId,available){
    if(!available||!this.snapshot||this.snapshot.recovery||this.busy||this.client.uncertain)return;
    const selected=this.q('[data-preferred]');
    selected.value=selected.value===entryId?'':entryId;
    this.q('[data-board-status]').textContent='';this.draw();
  }
  noteCard(){
    const note=this.note?.snapshot;
    if(!note)return null;
    const name=this.displayName(this.noteIdentity(note));
    const {row,identity,actions,action}=this.boardCard(VIRTUAL_NOTE_WORKSPACE_TARGET_ID,name);
    row.dataset.boardKind='virtual';
    if(note.profile?.area_id){const room=boardRoom({area_id:note.profile.area_id},this.workspace.hass);room.classList.add('settings-board-location');identity.append(room);}
    const visual=this.thumbnail(note.profile?.appearance??'Black',this.noteIdentity(note));
    this.markHiddenPreview(visual,note.visible);
    editButton(action(UI_LABELS.LibraryCategoryEdit,()=>this.openNoteEditor(this.note.snapshot)),UI_LABELS.LibraryCategoryEdit+' — '+name).dataset.noteSetting='edit';
    this.visibilityButton(action,note.visible,()=>this.changeNotePreference('visible')).dataset.noteSetting='visible';
    const preferred=this.q('[data-preferred]');
    this.favoriteButton(action,UI_LABELS.StartupBoard,note.visible&&preferred.value===VIRTUAL_NOTE_STARTUP_ENTRY_ID,note.visible,
      ()=>this.toggleStartupBoard(VIRTUAL_NOTE_STARTUP_ENTRY_ID,this.note.snapshot?.visible)).dataset.noteSetting='favorite';
    row.append(identity,visual,actions);
    return this.retainCard(row,this.noteCardSignature(note));
  }
  noteIdentity(note){
    return {entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,name:VIRTUAL_NOTE_DISPLAY_NAME,virtual:true,product:'Note',area_id:note?.profile?.area_id};
  }
  openNoteEditor(note){
    if(this.editorDialog||this.note.busy||this.note.needsRefresh||this.note.snapshot!==note)return;
    this.selectBoard(VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    const areas=Object.entries(this.workspace.hass?.areas??{}).map(([area_id,area])=>({area_id,name:area.name}));
    const appearance=document.createElement('select'),area=document.createElement('select'),name=document.createElement('input');
    name.value=VIRTUAL_NOTE_DISPLAY_NAME;name.readOnly=true;
    appearance.append(new Option(UI_LABELS.ColorBlack,'Black'),new Option(UI_LABELS.ColorWhite,'White'));
    appearance.value=note.profile?.appearance??'Black';
    area.append(new Option(T.noArea,''),...areas.map(room=>new Option(room.name,room.area_id)));
    if(note.profile?.area_id&&!areas.some(room=>room.area_id===note.profile.area_id))
      area.append(new Option(B.unavailableArea,note.profile.area_id));
    area.value=note.profile?.area_id??'';
    const editor=this.createEditor({entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,name:VIRTUAL_NOTE_DISPLAY_NAME,virtual:true,product:'Note'},appearance,{note,areas,fields:{name,appearance,area}});
    this.host.append(editor);dialogChrome(editor,'[data-editor-cancel]');editor.showModal();
  }
  async changeNotePreference(field){
    if(await this.note.change(field)===false&&this.settings.dialog.open&&this.settings.pageName==='boards')
      this.q('[data-board-status]').textContent='Note settings could not be confirmed. Refresh to check the current settings.';
  }
  cardSignature(row){return this.renderedCards?.get(row);}
  displayName(board){return boardDisplayName(board,this.workspace.hass);}
  syncNativeLabels(){
    if(!this.snapshot||this.settings.pageName!=='boards')return;
    for(const option of this.q('[data-preferred]').children){
      const board=this.snapshot.boards.find(row=>row.entry_id===option.value);
      const label=board?this.displayName(board)+(board.available?'':' · Unavailable'):
        option.value===VIRTUAL_NOTE_STARTUP_ENTRY_ID?this.displayName(this.noteIdentity(this.note?.snapshot)):option.textContent;
      if(option.textContent!==label)option.textContent=label;
    }
    this.drawRows({retainEditor:true});
  }
  noteCardSignature(note){
    const area=this.snapshot?.areas?.find(area=>area.area_id===note.profile?.area_id)?.name;
    return JSON.stringify([note.visible,note.profile,area,this.displayName(this.noteIdentity(note)),this.q('[data-preferred]').value===VIRTUAL_NOTE_STARTUP_ENTRY_ID]);
  }
  retainCard(row,signature){
    (this.renderedCards??=new WeakMap()).set(row,signature);
    return row;
  }
  draw(){
    const dismissed=this.editorDialog?.dataset.boardId;
    if(dismissed!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID){
      this.editorDialog?.close();this.editorDialog?.remove();this.editorDialog=null;
    }
    this.drawRows();
    this.workspace.initialRoomSetup?.mount(this.q('form'));
    if(this.editorDialog&&!this.editorDialog.open){dialogChrome(this.editorDialog,'[data-editor-cancel]');this.editorDialog.showModal();(this.snapshot.boards.find(board=>board.entry_id===this.editing)?.virtual?this.fields?.get(this.editing)?.name:this.fields?.get(this.editing)?.origin||this.fields?.get(this.editing)?.name)?.focus();}
    const preferred=this.q('[data-preferred]').value,missing=this.q('[data-board-missing-default]');missing.hidden=!preferred||preferred===VIRTUAL_NOTE_STARTUP_ENTRY_ID||!this.snapshot||this.snapshot.boards.some(board=>board.entry_id===preferred);missing.textContent=missing.hidden?'':B.startupDefaultUnavailableBoardNotConfigured;
    if(dismissed&&!this.editorDialog)[...this.q('[data-board-rows]').children].find(row=>row.dataset.boardId===dismissed)?.querySelector('.edit-button')?.focus();
  }
  drawRows({retainEditor=false}={}){
    const preferred=this.q('[data-preferred]').value,rows=[],host=this.q('[data-board-rows]');
    const oldRows=new Map([...host.children].map(row=>[row.dataset.boardId,row]));
    const focused=host.getRootNode?.().activeElement,scroll=host.scrollTop;
    if(!(this.selectedBoardId===VIRTUAL_NOTE_WORKSPACE_TARGET_ID&&this.note?.snapshot)&&!this.snapshot?.boards.some(board=>board.entry_id===this.selectedBoardId))this.selectedBoardId=this.snapshot?.boards[0]?.entry_id??null;
    for(const board of this.snapshot?.boards||[]){
      const old=oldRows.get(board.entry_id);
      const name=this.displayName(board);
      const signature=JSON.stringify([board,name,this.snapshot.version,this.snapshot.areas?.find(area=>area.area_id===board.area_id),
        this.workspace.hass?.areas?.[board.area_id]?.icon,this.inputs.get(board.entry_id).value,
        preferred===board.entry_id]);
      if(old&&(retainEditor&&this.editing===board.entry_id&&old.dataset.editing==='true'
        ||this.editing!==board.entry_id&&old.dataset.editing==='false'&&this.cardSignature(old)===signature)){rows.push(old);continue;}
      const {row,identity,actions,action}=this.boardCard(board.entry_id,name);
      row.dataset.boardKind=board.virtual?'virtual':'physical';
      row.dataset.editing=String(this.editing===board.entry_id);
      if(board.area_id){const location=document.createElement('span'),label=document.createElement('span'),icon=document.createElement('ha-icon');location.className='settings-board-location muted';const area=this.snapshot.areas?.find(area=>area.area_id===board.area_id)?.name||B.unavailableArea;icon.setAttribute('icon',this.workspace.hass?.areas?.[board.area_id]?.icon||'mdi:map-marker-outline');icon.setAttribute('aria-hidden','true');label.textContent=area;location.append(icon,label);identity.append(location);}
      const input=this.inputs.get(board.entry_id),visual=this.thumbnail(input.value,board);
      this.markHiddenPreview(visual,board.visible);
      editButton(action(UI_LABELS.LibraryCategoryEdit,()=>{if(this.busy||this.client.uncertain)return;if(this.editing)this.cancelEditor();this.editing=board.entry_id;this.draw();}),UI_LABELS.LibraryCategoryEdit+' — '+name);
      if(this.snapshot.version===2){
        const visible=board.visible!==false;
        this.visibilityButton(action,visible,()=>{if(!this.canNativeAction())return;const hidden=this.snapshot.boards.filter(row=>row.entry_id===board.entry_id?visible:row.visible===false).map(row=>row.entry_id);return this.save(hidden);});
      }
      this.favoriteButton(action,UI_LABELS.StartupBoard,preferred===board.entry_id,board.visible!==false,
        ()=>this.toggleStartupBoard(board.entry_id,board.visible!==false));
      if(this.snapshot.version===2&&!board.virtual){
        const test=action(T.test,()=>this.testConnection(board,test));test.dataset.boardUnavailable=String(!board.available);test.dataset.buttonFamily='Secondary';test.className='settings-board-test';test.textContent=T.test;
        const remove=trashButton(action(T.remove,()=>this.native.remove(board)),T.remove+' — '+name);actions.insertBefore(remove,actions.firstChild);
      }
      if(!board.virtual||!board.available){const status=document.createElement('span');status.className='settings-board-read-status muted';status.textContent=!board.available?B.unavailable:board.polling?T.automaticReads.replace('{minutes}',String(board.poll_interval_minutes??BOARD_POLL_INTERVAL.initial)):T.manualReads;actions.append(status);}
      row.append(identity,visual,actions);
      if(this.editing===board.entry_id){
        row.append(this.createEditor(board,input));
      }
      rows.push(this.retainCard(row,signature));
    }
    const note=this.note?.snapshot,oldNote=oldRows.get(VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    if(note)rows.push(oldNote&&(this.note.busy||this.cardSignature(oldNote)===this.noteCardSignature(note))?oldNote:this.noteCard());
    if(!rows.length){
      const empty=oldRows.get(undefined)??document.createElement('p');empty.dataset.noBoardCards='';
      empty.className='muted';empty.textContent=B.noConfiguredBoards;rows.push(empty);
    }
    const focusedRow=focused?.closest?.('[data-board-id]');
    const focusAction=focused?.matches?.('[data-board-row-action]')?focused.className:null;
    for(const old of [...host.children])if(!rows.includes(old))old.remove();
    rows.forEach((row,index)=>{
      if(host.children[index]!==row)host.insertBefore(row,host.children[index]??null);
    });
    this.selectBoard(this.selectedBoardId);
    this.syncBoardKind();
    if(focused?.isConnected&&host.contains(focused)&&host.getRootNode().activeElement!==focused)focused.focus({preventScroll:true});
    else if(focusedRow&&oldRows.get(focusedRow.dataset.boardId)===focusedRow&&!focusedRow.isConnected){
      const replacement=rows.find(row=>row.dataset.boardId===focusedRow.dataset.boardId);
      const next=focused===focusedRow?replacement:focusAction&&replacement&&
        [...replacement.querySelectorAll('[data-board-row-action]')].find(button=>button.className===focusAction);
      next?.focus?.({preventScroll:true});
    }
    if(scroll!==undefined&&host.scrollTop!==scroll)host.scrollTop=scroll;
    this.lock();
  }
  createEditor(board,input,noteEditor=null){
    const editor=document.createElement('dialog'),heading=document.createElement('h2'),help=document.createElement('p'),footer=document.createElement('footer'),cancel=document.createElement('button'),save=document.createElement('button'),feedback=document.createElement('p');
    editor.className='settings-board-editor';editor.dataset.boardId=board.entry_id;this.editorDialog=editor;heading.textContent=T.edit;help.textContent=T.editHelp;help.className='muted';boardFeedback(feedback);footer.className='board-editor-actions';
    const fields=noteEditor?.fields??this.fields?.get(board.entry_id);
    const readonlyName=document.createElement('input'),readonlyArea=document.createElement('select');
    readonlyName.value=boardDisplayName(board);readonlyName.disabled=readonlyArea.disabled=true;
    const sharedFields=fields?{...fields,appearance:input}:{name:readonlyName,area:readonlyArea,appearance:input,bit:{value:board.special_bit||'Heart'}};
    const thumbnail=finish=>{
      if(!noteEditor)return this.thumbnail(finish,board.product==='Note'?board:null,finish,true);
      return this.thumbnail(finish,this.noteIdentity(noteEditor.note));
    };
    const body=boardDetailsEditor({fields:sharedFields,physical:Boolean(fields&&!board.virtual),thumbnail,showSpecialBit:board.product!=='Note',areas:noteEditor?.areas??this.snapshot?.areas??[],hass:this.workspace.hass,
      checkAddress:()=>this.checkAddress(board,fields.origin.value,feedback)});
    body.className+=' settings-board-editor-fields';
    body.addEventListener('input',()=>boardFeedback(feedback));body.addEventListener('change',()=>boardFeedback(feedback));
    cancel.type=save.type='button';save.dataset.boardRowAction='';cancel.dataset.editorCancel='';cancel.dataset.boardRowAction='';cancel.textContent=UI_LABELS.Cancel;cancel.onclick=()=>this.cancelEditor();save.textContent=T.save;save.className='primary';save.onclick=async()=>{await this.save();if(this.editorDialog===editor){boardFeedback(feedback,this.q('[data-board-error]').textContent,'error');}};
    if(noteEditor){
      help.textContent='Choose the Note color and Home Assistant room.';
      save.dataset.noteSetting='save';cancel.dataset.noteSetting='cancel';
      save.onclick=async()=>{
        const profile={appearance:fields.appearance.value,area_id:fields.area.value||null};
        save.disabled=cancel.disabled=fields.appearance.disabled=fields.area.disabled=true;
        fields.area.syncAreaPicker?.();
        const applied=await this.note.saveProfile(noteEditor.note,profile);
        if(this.editorDialog!==editor)return;
        if(applied){
          this.cancelEditor();
          void this.workspace.notePlayground?.refresh?.();
        }else{
          save.disabled=true;cancel.disabled=false;
          boardFeedback(feedback,'The Note settings changed or could not be confirmed. Close and reopen the editor.','error');
        }
      };
    }
    editor.append(heading);
    if(!board.virtual){const id=document.createElement('small');id.className='board-hardware-id';id.dataset.dialogHeaderMeta='';id.textContent=`${T.boardId}: ${board.board_id||''}`;id.title=board.board_id||'';editor.append(id);}footer.append(feedback,cancel,save);editor.append(help,body,footer);editor.oncancel=event=>{event.preventDefault();if(!this.busy)this.cancelEditor();};return editor;
  }
  async save(hidden){
    if(this.busy||!this.snapshot||this.client.uncertain)return;
    const generation=++this.generation,connection=this.workspace.hass?.connection;
    let draft;
    try{draft={revision:this.snapshot.revision,preferred_entry_id:this.q('[data-preferred]').value||null,appearances:this.snapshot.boards.map(board=>({entry_id:board.entry_id,appearance:this.inputs.get(board.entry_id).value}))};if(this.snapshot.version===2){draft.baseline=this.snapshot.baseline;draft.native_before=this.snapshot.boards.map(board=>this.nativeRow(board));draft.native_after=this.snapshot.boards.map(board=>this.nativeDraft(board));}}
    catch{this.q('[data-board-error]').textContent=B.enterABoardNameBetween1And;this.lock();return;}
    if(Array.isArray(hidden))draft.hidden_entry_ids=hidden;
    const metadataBoards=changedNativeBoards(this.snapshot,draft);
    this.busy=true;this.lock();this.q('[data-board-error]').textContent='';this.q('[data-board-status]').textContent='';
    try{const result=await this.client.save(draft);if(this.active(generation,connection)){if(metadataBoards.length)await this.metadata.synchronize({...result,boards:result.boards.filter(row=>metadataBoards.includes(row.entry_id))},()=>{if(!this.active(generation,connection))throw new Error('Board settings changed.');});await savedFeedback(this.editorDialog?.querySelector('.primary')||this.q('[data-board-save]'));if(!this.active(generation,connection))return;this.workspace.stopPreview?.();this.workspace.stopCurrentMotion();this.adopt(result);this.workspace.startCurrentMotion();this.q('[data-board-status]').textContent='';if(this.workspace.session?.hass&&result.boards.some(row=>row.entry_id===this.workspace.entryId))this.workspace.session.connect(this.workspace.hass,this.workspace.entryId,this.workspace.values).catch(()=>{});}}
    catch{if(this.active(generation,connection)){this.client.uncertain=true;this.q('[data-board-error]').textContent=NOT_CONFIRMED;this.q('[data-board-status]').textContent='';}}
    finally{if(generation===this.generation){this.busy=false;this.lock();}}
  }
  nativeRow(board){return {...Object.fromEntries(['entry_id','name','virtual','device_id','area_id','polling'].map(key=>[key,board[key]])),...Object.fromEntries(['board_id','origin','subscribe_to_updates','poll_interval_minutes','product'].filter(key=>Object.hasOwn(board,key)).map(key=>[key,board[key]])),...(board.special_bit==='Degree'?{special_bit:'Degree'}:{})};}
  nativeDraft(board){
    const fields=this.fields.get(board.entry_id);
    if(!validateBoardDetails(fields,{physical:!board.virtual}))throw new Error();
    const native=this.nativeRow(board);
    delete native.special_bit;delete native.poll_interval_minutes;
    if(fields.bit?.value==='Degree')native.special_bit='Degree';
    native.area_id=fields.area.value||null;
    if(!board.virtual){
      native.name=fields.name.value.trim();native.polling=fields.polling.checked;native.origin=fields.origin.value;
      native.subscribe_to_updates=board.subscribe_to_updates!==false;
      const interval=Number(fields.pollInterval?.value??board.poll_interval_minutes??BOARD_POLL_INTERVAL.initial);
      if(interval!==BOARD_POLL_INTERVAL.initial)native.poll_interval_minutes=interval;
    }else native.name=boardDisplayName(board);
    return native;
  }
  async checkAddress(board,address,feedback){
    if(this.busy||this.client.uncertain||!this.snapshot?.boards.includes(board))return;
    const generation=this.generation,connection=this.workspace.hass?.connection,editor=this.editorDialog;this.busy=true;this.lock();boardFeedback(feedback);
    const input=this.fields.get(board.entry_id)?.origin;setBoardFieldError(input);
    const current=()=>this.active(generation,connection)&&this.editorDialog===editor&&input?.value===address;
    try{await this.workspace.hass.callWS({type:'vestahome/board_management',action:'check_address',settings:JSON.stringify({entry_id:board.entry_id,origin:address})});if(current())boardFeedback(feedback,B.theAddressIsRespondingSavingWillValidate,'success');}
    catch{if(current()){boardFeedback(feedback,T.testFailed,'error');setBoardFieldError(input,T.setupErrors.address_unreachable);}}finally{if(generation===this.generation){this.busy=false;this.lock();}}
  }
  updateMetadata(value){
    if(value.version!==2||!Array.isArray(this.workspace.capabilities?.boards))return;
    const previous=new Map(this.workspace.capabilities.boards.map(board=>[board.entry_id,board]));
    const workspace=this.workspace,note=workspace.notePlayground;
    const active=note?.active?(note.physicalTarget?.entry_id??VIRTUAL_NOTE_WORKSPACE_TARGET_ID):workspace.entryId;
    const boards=value.boards.filter(board=>board.available&&board.visible!==false&&board.product!=='Note').map(board=>({
      ...previous.get(board.entry_id),entry_id:board.entry_id,name:boardDisplayName(board),virtual:board.virtual,
      appearance:board.appearance,area_id:board.area_id,special_bit:board.special_bit,
    }));
    const source=workspace.capabilities;
    const capabilities=workspace.capabilities={...source,boards,preferred_entry_id:value.preferred_entry_id};
    workspace.applyPhysicalNoteMetadata?.(value,source);
    workspace.updatePicker?.();
    const targets=visibleConfiguredTargets(capabilities);
    if(workspace.name){
      const selected=active===VIRTUAL_NOTE_WORKSPACE_TARGET_ID?this.noteIdentity(note?.snapshot):targets.find(board=>board.entry_id===active);
      workspace.name.textContent=selected?boardDisplayName(selected,workspace.hass):B.unavailableBoard;
    }
    const retired=active&&active!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID&&!targets.some(board=>board.entry_id===active);
    if(!workspace.picker||active&&!retired)return;
    const first=targets.find(board=>board.entry_id===value.preferred_entry_id)||targets.find(board=>!board.virtual)||targets[0];
    const preferVirtualNote=value.preferred_entry_id===VIRTUAL_NOTE_STARTUP_ENTRY_ID
      &&note?.available&&workspace.selectVisibleVirtualNoteFallback;
    if(first&&!preferVirtualNote){
      void Promise.resolve(workspace.selectEditorTarget(first.entry_id)).catch(()=>{});
      return;
    }
    workspace.entryId=null;
    workspace.session.disconnect({preserveState:true});
    workspace.session.setNotice('No visible board is selected. Manage board visibility in Settings.',true);
    workspace.update();
    void workspace.selectVisibleVirtualNoteFallback?.(capabilities,first?.entry_id).catch(()=>{});
  }
  dirty(){return Boolean(this.snapshot&&(this.q('[data-preferred]').value!==(this.snapshot.preferred_entry_id??'')||this.snapshot.boards.some(board=>{const fields=this.fields?.get(board.entry_id);return this.inputs.get(board.entry_id)?.value!==(board.appearance??this.settings.current.finish)||(fields&&((fields.bit?.value||'Heart')!==(board.special_bit||'Heart')||fields.name.value!==boardDisplayName(board)||(fields.area.value||null)!==board.area_id||(!board.virtual&&(fields.polling.checked!==board.polling||fields.origin.value!==(board.origin||'')||(fields.pollInterval&&fields.pollInterval.value!==fields.pollInterval.defaultValue)))));})));}
  canNativeAction(){if(!this.settings.dialog.open||!this.workspace.isConnected||this.confirmDialog?.open||this.busy||this.client.uncertain||!this.snapshot||this.snapshot.recovery)return false;if(this.dirty()){this.report(T.saveFirst);return false;}return true;}
  report(text){this.q('[data-board-error]').textContent=text;this.q('[data-board-status]').textContent='';this.lock();}
  confirm(title,help,{board=null,destructive=false}={}){
    return new Promise(resolve=>{
      const dialog=document.createElement('dialog');this.confirmDialog=dialog;
      const heading=document.createElement('h2'),body=document.createElement('div'),text=document.createElement('p'),footer=document.createElement('footer'),cancel=document.createElement('button'),yes=document.createElement('button');
      heading.textContent=title;text.textContent=help;cancel.textContent=T.cancel;yes.textContent=destructive?T.deleteBoard:T.confirm;cancel.type=yes.type='button';cancel.dataset.cancel='';
      buttonFamily(cancel,'Secondary');buttonFamily(yes,destructive?'Destructive':'Secondary');
      if(destructive){dialog.className='board-delete-review';body.className='board-delete-body';yes.classList.add('delete-button');}
      if(board)body.append(boardIdentity(board,this.workspace.hass));body.append(text);dialog.append(heading,body,footer);footer.append(cancel,yes);
      let accepted=false;yes.onclick=()=>{accepted=true;dialog.close();};cancel.onclick=()=>dialog.close();dialog.onclose=()=>{dialog.remove();if(this.confirmDialog===dialog)this.confirmDialog=null;resolve(accepted&&this.settings.dialog.open);};
      this.workspace.shadowRoot.append(dialog);dialogChrome(dialog,'[data-cancel]');confirmDialogOnEnter(dialog,yes);dialog.showModal();cancel.focus();
    });
  }
  drawRecovery(){
    const host=this.q('[data-board-recovery]');if(!host)return;host.replaceChildren();const recovery=this.snapshot.recovery;if(!recovery)return;
    const help=document.createElement('p'),list=document.createElement('ul');help.className='error';help.textContent=T.recovery;
    for(const board of recovery.requested.boards){const item=document.createElement('li');item.textContent=`${boardDisplayName(board)} · ${board.appearance} · ${this.snapshot.areas.find(area=>area.area_id===board.area_id)?.name||T.noArea} · ${board.virtual?'Playground':board.polling?'Automatic reads on':'Automatic reads off'}${board.entry_id===recovery.requested.preferred_entry_id?' · Startup default':''}`;list.append(item);}
    host.append(help,list);for(const [action,label] of [['finish',T.finish],['keep_current',T.keep]]){const button=document.createElement('button');button.type='button';button.dataset.boardRecover=action;button.textContent=label;button.onclick=()=>this.recover(action==='keep_current');host.append(button);}this.lock();
  }
  async recover(keep){
    const snapshot=this.snapshot,generation=this.generation,connection=this.workspace.hass?.connection;if(this.busy||!snapshot?.recovery||(!keep&&!snapshot.recovery.can_finish)||!await this.confirm(keep?T.keep:T.finish,keep?T.keepHelp:T.finishHelp)||!this.active(generation,connection)||snapshot!==this.snapshot)return;
    this.busy=true;this.lock();try{const result=await this.client.recover(snapshot.baseline,keep);if(this.active(generation,connection)){this.adopt(result);this.q('[data-board-status]').textContent=keep?B.currentSettingsRetained:B.recordedSaveCompleted;}}catch{if(this.active(generation,connection))this.report(T.unknown);}finally{this.busy=false;this.lock();}
  }
  async testConnection(board,button){
    if(this.busy||this.native?.busy||this.client.uncertain||!board.available||!this.settings.dialog.open||!this.workspace.isConnected||!this.snapshot?.boards.includes(board))return;const generation=this.generation,connection=this.workspace.hass?.connection,boardName=boardDisplayName(board,this.workspace.hass);this.busy=true;this.lock();
    const status=this.q('[data-board-status]');status.textContent='';
    try{await this.workspace.hass.callWS({type:'vestahome/refresh',entry_id:board.entry_id,...(board.product==='Note'?{product:'Note'}:{})});if(this.active(generation,connection)){const result=document.createElement('span');result.className='text-success';result.textContent=`${boardName}: ${T.testDone}`;status.replaceChildren(result);this.q('[data-board-error]').textContent='';await savedFeedback(button,{label:`${boardName}: ${T.testDone}`});}}
    catch{if(this.active(generation,connection))this.report(`${boardName}: ${T.testFailed}`);}finally{this.busy=false;this.lock();}
  }
}
