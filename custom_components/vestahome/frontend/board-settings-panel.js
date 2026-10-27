import {UI_LABELS} from './board-labels.js';
import {BoardSettingsClient} from './board-settings-client.js';
import {editButton,trashButton,roomIcon} from './library-icons.js';
import {BOARD_TEXT as T} from './board-management-text.js';
import {BoardNativeActions} from './board-native-actions.js';
import {specialBitChoices,choiceField} from './special-bit.js';
import {dialogChrome,syncDialogChrome,savedFeedback} from './dialog-chrome.js';

const NOT_CONFIRMED='Board settings were not confirmed. Refresh board settings before saving again. Do not publish to repair Settings.';
// Decorative identity only, never an outbound draft. Match WPF's explicit overflow marker.
export function boardIdentityPreview(name,location,glyphs={}){
  const bits=Array(132).fill('Blank'),area=[...`LOCATION: ${location}`.trim().toUpperCase()],title=[...name.trim().toUpperCase()],areaRows=Math.min(2,Math.max(1,Math.ceil(area.length/22))),nameRows=Math.min(6-areaRows,Math.max(1,Math.ceil(title.length/22)));
  const lines=(text,start,rows,center)=>{const capacity=rows*22,label=text.length>capacity?[...text.slice(0,capacity-3),'.','.','.']:text;for(let row=0;row<rows;row++){const segment=label.slice(row*22,(row+1)*22),offset=(start+row)*22+(center?Math.floor((22-segment.length)/2):0);segment.forEach((character,index)=>{bits[offset+index]=glyphs[character]??glyphs['?']??'Blank';});}};
  lines(title,Math.floor((6-areaRows-nameRows)/2),nameRows,true);lines(area,6-areaRows,areaRows,false);return bits;
}
export class BoardSettingsPanel {
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.client=new BoardSettingsClient(()=>this.workspace.hass,{management:true});this.native=new BoardNativeActions(this);this.fields=new Map();
    this.host=settings.q('[data-board-settings]');this.generation=0;this.busy=false;this.snapshot=null;this.inputs=new Map();
    this.host.innerHTML=`<form><div data-board-recovery></div><div data-board-rows class="settings-board-list"></div><label class="settings-accessible-help">${UI_LABELS.StartupBoardSelected}<select data-preferred tabindex="-1"></select></label><p data-board-missing-default class="muted" hidden></p>
      <p data-board-error class="error" role="alert"></p><p data-board-status role="status"></p>
      <footer><button type="button" data-board-refresh>refresh</button><button type="button" data-board-cancel>${UI_LABELS.Cancel}</button><button type="submit" data-board-save class="primary">${UI_LABELS.Save}</button></footer></form>`;
    this.q('form').onsubmit=event=>{event.preventDefault();this.save();};
    this.q('form').oninput=()=>{this.q('[data-board-status]').textContent='';this.q('[data-board-error]').textContent=this.client.uncertain?NOT_CONFIRMED:'';};
    this.q('[data-board-refresh]').onclick=()=>this.open();this.q('[data-board-cancel]').onclick=()=>settings.close();
    this.q('[data-board-add]').onclick=()=>this.native.begin();
    this.host.addEventListener('keydown',event=>{if(event.key==='Escape'&&this.editing){event.preventDefault();event.stopPropagation();if(!this.busy)this.cancelEditor();}});
    this.lock();
  }
  q(selector){return this.host.querySelector(selector)||this.settings.q(selector);}
  active(generation,connection){return generation===this.generation&&this.settings.dialog.open&&this.workspace.isConnected&&connection===this.workspace.hass?.connection;}
  close(){this.generation++;this.client.invalidate();this.native?.close();this.editorDialog?.close();this.editorDialog?.remove();this.editorDialog=null;this.confirmDialog?.close();this.confirmDialog?.remove();this.confirmDialog=null;this.snapshot=null;this.editing=null;this.inputs.clear();this.fields?.clear();this.q('[data-board-recovery]')?.replaceChildren();this.q('[data-board-rows]').replaceChildren();this.q('[data-preferred]').replaceChildren();this.q('[data-board-error]').textContent='';this.q('[data-board-status]').textContent='';}
  lock(){
    const disabled=this.busy||this.native?.busy||!this.snapshot;
    for(const input of this.inputs.values())input.disabled=disabled||Boolean(this.snapshot?.recovery);
    for(const fields of this.fields?.values()||[])for(const [name,input] of Object.entries(fields))input.disabled=disabled||Boolean(this.snapshot?.recovery)||(name==='area'&&input.dataset.unavailable==='true');
    for(const button of this.host.querySelectorAll('[data-board-row-action]'))button.disabled=disabled||this.client.uncertain||button.dataset.boardUnavailable==='true';
    this.q('[data-preferred]').disabled=disabled||Boolean(this.snapshot?.recovery);
    this.q('[data-board-save]').disabled=disabled||this.client.uncertain;
    this.q('[data-board-save]').title=this.busy?'Wait for the current settings request.':!this.snapshot||this.client.uncertain?'Refresh board settings before saving.':'Save board settings in Home Assistant.';
    this.q('[data-board-refresh]').disabled=this.busy;
    if(this.editorDialog){const cancel=this.editorDialog.querySelector('[data-editor-cancel]');if(cancel)cancel.disabled=this.busy;syncDialogChrome(this.editorDialog,'[data-editor-cancel]');}
    const add=this.q('[data-board-add]');if(add){add.disabled=disabled||this.client.uncertain;add.title=this.dirty()?T.saveFirst:T.add;}
    for(const button of this.host.querySelectorAll('[data-board-recover]'))button.disabled=disabled||(button.dataset.boardRecover==='finish'&&!this.snapshot?.recovery?.can_finish);
  }
  async open(){
    const generation=++this.generation,connection=this.workspace.hass?.connection;
    this.busy=true;this.snapshot=null;this.lock();this.q('[data-board-error]').textContent='';this.q('[data-board-status]').textContent='Loading board settings…';
    try{const value=await this.client.read();if(this.active(generation,connection)){this.adopt(value);this.q('[data-board-status]').textContent='';}}
    catch{if(this.active(generation,connection)){this.snapshot=null;this.q('[data-board-error]').textContent=NOT_CONFIRMED;this.q('[data-board-status]').textContent='';}}
    finally{if(generation===this.generation){this.busy=false;this.lock();}}
  }
  adopt(value){
    this.snapshot=value;this.editing=null;this.inputs.clear();this.fields=new Map();
    for(const board of value.boards){
      const input=document.createElement('select');
      input.append(new Option(UI_LABELS.ColorBlack,'Black'),new Option(UI_LABELS.ColorWhite,'White'));
      input.value=board.appearance??this.settings.current.finish;input.setAttribute('aria-label',`${board.name} · ${UI_LABELS.BoardAppearanceLabel}`);
      this.inputs.set(board.entry_id,input);
      if(value.version===2){
        const name=document.createElement('input'),area=document.createElement('select'),polling=document.createElement('input');name.type='text';name.maxLength=256;name.value=board.name;name.required=true;
        area.append(new Option(T.noArea,''),...value.areas.map(row=>new Option(row.name,row.area_id)));if(board.area_id&&!value.areas.some(row=>row.area_id===board.area_id))area.append(new Option('Unavailable Area',board.area_id));area.value=board.area_id??'';area.dataset.unavailable=String(board.device_id===null);area.title=board.device_id===null?T.noDevice:T.area;
        polling.type='checkbox';polling.checked=board.polling;this.fields.set(board.entry_id,{name,area,polling,bit:{value:board.special_bit||'Heart'}});
      }
    }
    const options=[new Option('No preferred board',''),...value.boards.map(board=>new Option(board.name+(board.available?'':' · Unavailable'),board.entry_id))];
    if(value.preferred_entry_id&&!value.boards.some(board=>board.entry_id===value.preferred_entry_id))options.push(new Option('Unavailable board (not configured)',value.preferred_entry_id));
    this.q('[data-preferred]').replaceChildren(...options);this.q('[data-preferred]').value=value.preferred_entry_id??'';
    this.draw();
    this.drawRecovery();
    if(!value.recovery){this.workspace.boardSettings=value;this.updateMetadata(value);this.workspace.applyBoardAppearance?.();this.workspace.update();this.workspace.renderPreview?.();}
  }
  thumbnail(appearance,board=null,label=null,sample=false){
    const visual=document.createElement('div');visual.className='board settings-board-thumbnail';visual.dataset.finish=appearance;visual.setAttribute('aria-hidden','true');
    const area=this.snapshot?.areas?.find(area=>area.area_id===board?.area_id)?.name||(board?.area_id?'Unavailable Area':'');
    const glyphs=this.workspace.capabilities.glyphs||this.workspace.draft?.glyphs||{},bits=board?boardIdentityPreview(board.name,area,glyphs):Array(132).fill('Blank');
    if(label){const text=[...label.toUpperCase()],start=sample?7+Math.floor((7-text.length)/2):66+Math.floor((22-text.length)/2);text.forEach((character,index)=>{bits[start+index]=glyphs[character]??'Blank';});}
    if(sample)visual.dataset.appearanceSample='true';
    this.workspace.libraryPanel.renderer(visual,bits,this.workspace.capabilities.display);
    return visual;
  }
  cancelEditor(){
    const board=this.snapshot?.boards.find(row=>row.entry_id===this.editing);
    if(board)this.inputs.get(board.entry_id).value=board.appearance??this.settings.current.finish;
    const fields=this.fields?.get(board?.entry_id);if(fields){fields.name.value=board.name;fields.area.value=board.area_id??'';fields.polling.checked=board.polling;if(fields.bit)fields.bit.value=board.special_bit||'Heart';}
    this.editing=null;this.draw();
  }
  selectBoard(identity){
    this.selectedBoardId=identity;
    for(const row of this.q('[data-board-rows]').children){const selected=row.dataset.boardId===identity;row.dataset.selected=String(selected);row.setAttribute('aria-current',String(selected));}
  }
  draw(){
    const dismissed=this.editorDialog?.dataset.boardId;
    this.editorDialog?.close();this.editorDialog?.remove();this.editorDialog=null;
    const preferred=this.q('[data-preferred]').value,rows=[];
    if(!this.snapshot?.boards.some(board=>board.entry_id===this.selectedBoardId))this.selectedBoardId=this.snapshot?.boards[0]?.entry_id??null;
    for(const board of this.snapshot?.boards||[]){
      const row=document.createElement('section');row.className='settings-board-card';row.dataset.boardId=board.entry_id;row.dataset.editing=String(this.editing===board.entry_id);row.dataset.selected=String(this.selectedBoardId===board.entry_id);row.tabIndex=0;row.setAttribute('role','group');row.setAttribute('aria-label',board.name);row.setAttribute('aria-current',String(this.selectedBoardId===board.entry_id));
      row.onclick=row.onfocusin=()=>this.selectBoard(board.entry_id);
      row.onkeydown=event=>{if(event.target===row&&['Enter',' '].includes(event.key)){event.preventDefault();this.selectBoard(board.entry_id);}};
      const identity=document.createElement('div'),name=document.createElement('strong');identity.className='settings-board-identity';name.textContent=board.name;identity.append(name);if(board.area_id){const location=document.createElement('span'),label=document.createElement('span');location.className='settings-board-location muted';const area=this.snapshot.areas?.find(area=>area.area_id===board.area_id)?.name||'Unavailable Area';location.innerHTML=roomIcon(area);label.textContent=area;location.append(label);identity.append(location);}
      const input=this.inputs.get(board.entry_id),visual=this.thumbnail(input.value,board),actions=document.createElement('div');actions.className='settings-board-actions';
      const action=(label,run)=>{const button=document.createElement('button');button.type='button';button.dataset.boardRowAction='';button.title=label;button.setAttribute('aria-label',label+' — '+board.name);button.onclick=run;actions.append(button);return button;};
      editButton(action(UI_LABELS.LibraryCategoryEdit,()=>{if(this.busy||this.client.uncertain)return;if(this.editing)this.cancelEditor();this.editing=board.entry_id;this.draw();}),UI_LABELS.LibraryCategoryEdit+' — '+board.name);
      const favorite=action(UI_LABELS.StartupBoardSelected,()=>{if(this.busy||this.client.uncertain)return;this.q('[data-preferred]').value=preferred===board.entry_id?'':board.entry_id;this.q('[data-board-status]').textContent='';this.draw();});
      favorite.className='settings-board-default';favorite.setAttribute('aria-pressed',String(preferred===board.entry_id));favorite.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z"/></svg>';
      if(this.snapshot.version===2&&!board.virtual){
        const test=action(T.test,()=>this.testConnection(board));test.dataset.boardUnavailable=String(!board.available);test.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m4 12 5 5L20 5"/></svg>';
        trashButton(action(T.remove,()=>this.native.remove(board)),T.remove+' — '+board.name);
      }
      if(!board.virtual||!board.available){const status=document.createElement('span');status.className='settings-board-read-status muted';status.textContent=!board.available?'Unavailable':board.polling?T.automaticReads:T.manualReads;actions.append(status);}
      row.append(identity,visual,actions);
      if(this.editing===board.entry_id){
        row.append(this.createEditor(board,input));
      }
      rows.push(row);
    }
    if(!rows.length){const empty=document.createElement('p');empty.className='muted';empty.textContent='No configured boards';rows.push(empty);}
    this.q('[data-board-rows]').replaceChildren(...rows);
    if(this.editorDialog){dialogChrome(this.editorDialog,'[data-editor-cancel]');this.editorDialog.showModal();(this.fields?.get(this.editing)?.name||this.editorDialog.querySelector('button'))?.focus();}
    const missing=this.q('[data-board-missing-default]');missing.hidden=!preferred||this.snapshot.boards.some(board=>board.entry_id===preferred);missing.textContent=missing.hidden?'':'Startup default: unavailable board (not configured).';
    this.lock();
    if(dismissed&&!this.editorDialog)[...this.q('[data-board-rows]').children].find(row=>row.dataset.boardId===dismissed)?.querySelector('.edit-button')?.focus();
  }
  createEditor(board,input){
    const editor=document.createElement('dialog'),heading=document.createElement('h2'),help=document.createElement('p'),body=document.createElement('div'),footer=document.createElement('footer'),cancel=document.createElement('button'),save=document.createElement('button'),feedback=document.createElement('p');
    editor.className='settings-board-editor';editor.dataset.boardId=board.entry_id;this.editorDialog=editor;heading.textContent=T.edit;help.textContent=T.editHelp;help.className='muted';body.className='settings-board-editor-fields';feedback.className='error';feedback.setAttribute('role','alert');
    const field=(text,control)=>{const label=document.createElement('label');label.textContent=text;label.append(control);body.append(label);return label;},fields=this.fields?.get(board.entry_id);
    if(fields)field(T.boardName,fields.name);
    const colors=document.createElement('div');colors.className='settings-board-colors';colors.setAttribute('role','group');colors.setAttribute('aria-label',T.color);
    for(const [name,value]of [[UI_LABELS.ColorBlack,'Black'],[UI_LABELS.ColorWhite,'White']]){const choice=document.createElement('button');choice.type='button';choice.dataset.boardRowAction='';choice.dataset.appearance=value;choice.setAttribute('aria-label',name);choice.setAttribute('aria-pressed',String(input.value===value));choice.append(this.thumbnail(value,null,name,true));choice.onclick=()=>{if(input.disabled)return;input.value=value;bitChoices.dataset.finish=value;for(const button of colors.children)button.setAttribute('aria-pressed',String(button===choice));};colors.append(choice);}
    input.hidden=true;const colorLabel=choiceField(T.color,colors);colorLabel.append(input);const bitChoices=specialBitChoices(fields?.bit?.value||board.special_bit||'Heart',value=>{if(fields?.bit&&!input.disabled)fields.bit.value=value;},input.value);const bitLabel=choiceField('Bit',bitChoices);const pair=document.createElement('div');pair.className='board-color-bit';pair.append(colorLabel,bitLabel);body.append(pair);
    if(fields){field(T.area,fields.area);if(!board.virtual)field(T.polling,fields.polling);}
    if(fields&&!board.virtual){const connection=document.createElement('button');connection.type='button';connection.dataset.boardRowAction='';connection.textContent=T.connection;connection.onclick=()=>{this.native.begin(board);feedback.textContent=this.q('[data-board-error]').textContent;};body.append(connection);}
    cancel.type=save.type='button';save.dataset.boardRowAction='';cancel.dataset.editorCancel='';cancel.textContent=UI_LABELS.Cancel;cancel.onclick=()=>this.cancelEditor();save.textContent=T.save;save.className='primary';save.onclick=async()=>{await this.save();if(this.editorDialog===editor){feedback.textContent=this.q('[data-board-error]').textContent;}};
    footer.append(cancel,save);editor.append(heading,help,body,feedback,footer);editor.oncancel=event=>{event.preventDefault();if(!this.busy)this.cancelEditor();};return editor;
  }
  async save(){
    if(this.busy||!this.snapshot||this.client.uncertain)return;
    const generation=++this.generation,connection=this.workspace.hass?.connection;
    let draft;
    try{draft={revision:this.snapshot.revision,preferred_entry_id:this.q('[data-preferred]').value||null,appearances:this.snapshot.boards.map(board=>({entry_id:board.entry_id,appearance:this.inputs.get(board.entry_id).value}))};if(this.snapshot.version===2){draft.baseline=this.snapshot.baseline;draft.native_before=this.snapshot.boards.map(board=>this.nativeRow(board));draft.native_after=this.snapshot.boards.map(board=>{const fields=this.fields.get(board.entry_id),name=fields.name.value.trim();if(!name||[...name].length>256)throw new Error();const native=this.nativeRow(board);delete native.special_bit;return {...native,...(fields.bit?.value==='Degree'?{special_bit:'Degree'}:{}),name,area_id:fields.area.value||null,polling:board.virtual?board.polling:fields.polling.checked};});}}
    catch{this.q('[data-board-error]').textContent='Enter a board name between 1 and 256 characters';this.lock();return;}
    this.busy=true;this.lock();this.q('[data-board-error]').textContent='';this.q('[data-board-status]').textContent='Saving board settings…';
    try{const result=await this.client.save(draft);if(this.active(generation,connection)){await savedFeedback(this.editorDialog?.querySelector('.primary')||this.q('[data-board-save]'));if(!this.active(generation,connection))return;this.workspace.stopPreview?.();this.workspace.stopCurrentMotion();this.adopt(result);this.workspace.startCurrentMotion();this.q('[data-board-status]').textContent='';if(this.workspace.session?.hass&&result.boards.some(row=>row.entry_id===this.workspace.entryId))this.workspace.session.connect(this.workspace.hass,this.workspace.entryId,this.workspace.values).catch(()=>{});}}
    catch{if(this.active(generation,connection)){this.client.uncertain=true;this.q('[data-board-error]').textContent=NOT_CONFIRMED;this.q('[data-board-status]').textContent='';}}
    finally{if(generation===this.generation){this.busy=false;this.lock();}}
  }
  nativeRow(board){return {...Object.fromEntries(['entry_id','name','virtual','device_id','area_id','polling'].map(key=>[key,board[key]])),...(board.special_bit==='Degree'?{special_bit:'Degree'}:{})};}
  updateMetadata(value){
    if(value.version!==2||!Array.isArray(this.workspace.capabilities?.boards))return;
    const active=this.workspace.entryId,boards=value.boards.filter(board=>board.available).map(board=>({entry_id:board.entry_id,name:board.name,virtual:board.virtual,appearance:board.appearance,...(board.special_bit==='Degree'?{special_bit:'Degree'}:{})}));
    this.workspace.capabilities={...this.workspace.capabilities,boards,preferred_entry_id:value.preferred_entry_id};
    if(this.workspace.picker){const options=boards.map(board=>new Option(board.name,board.entry_id));if(active&&!boards.some(board=>board.entry_id===active)){const missing=new Option('Unavailable board',active);missing.disabled=true;options.push(missing);}this.workspace.picker.replaceChildren(...options);this.workspace.picker.value=active??'';}
    if(this.workspace.name)this.workspace.name.textContent=value.boards.find(board=>board.entry_id===active)?.name||'Unavailable board';
  }
  dirty(){return Boolean(this.snapshot&&(this.q('[data-preferred]').value!==(this.snapshot.preferred_entry_id??'')||this.snapshot.boards.some(board=>{const fields=this.fields?.get(board.entry_id);return this.inputs.get(board.entry_id)?.value!==(board.appearance??this.settings.current.finish)||(fields&&((fields.bit?.value||'Heart')!==(board.special_bit||'Heart')||fields.name.value!==board.name||(fields.area.value||null)!==board.area_id||(!board.virtual&&fields.polling.checked!==board.polling)));})));}
  canNativeAction(){if(!this.settings.dialog.open||!this.workspace.isConnected||this.confirmDialog?.open||this.busy||this.client.uncertain||!this.snapshot||this.snapshot.recovery)return false;if(this.dirty()){this.report(T.saveFirst);return false;}return true;}
  report(text){this.q('[data-board-error]').textContent=text;this.q('[data-board-status]').textContent='';this.lock();}
  confirm(title,help){
    return new Promise(resolve=>{const dialog=document.createElement('dialog');this.confirmDialog=dialog;const heading=document.createElement('h2'),text=document.createElement('p'),footer=document.createElement('footer'),cancel=document.createElement('button'),yes=document.createElement('button');heading.textContent=title;text.textContent=help;cancel.textContent=T.cancel;yes.textContent=T.confirm;cancel.type=yes.type='button';cancel.dataset.cancel='';dialog.append(heading,text,footer);footer.append(cancel,yes);let accepted=false;yes.onclick=()=>{accepted=true;dialog.close();};cancel.onclick=()=>dialog.close();dialog.onclose=()=>{dialog.remove();if(this.confirmDialog===dialog)this.confirmDialog=null;resolve(accepted&&this.settings.dialog.open);};this.workspace.shadowRoot.append(dialog);dialogChrome(dialog,'[data-cancel]');dialog.showModal();cancel.focus();});
  }
  drawRecovery(){
    const host=this.q('[data-board-recovery]');if(!host)return;host.replaceChildren();const recovery=this.snapshot.recovery;if(!recovery)return;
    const help=document.createElement('p'),list=document.createElement('ul');help.className='error';help.textContent=T.recovery;
    for(const board of recovery.requested.boards){const item=document.createElement('li');item.textContent=`${board.name} · ${board.appearance} · ${this.snapshot.areas.find(area=>area.area_id===board.area_id)?.name||T.noArea} · ${board.virtual?'Playground':board.polling?'Automatic reads on':'Automatic reads off'}${board.entry_id===recovery.requested.preferred_entry_id?' · Startup default':''}`;list.append(item);}
    host.append(help,list);for(const [action,label] of [['finish',T.finish],['keep_current',T.keep]]){const button=document.createElement('button');button.type='button';button.dataset.boardRecover=action;button.textContent=label;button.onclick=()=>this.recover(action==='keep_current');host.append(button);}this.lock();
  }
  async recover(keep){
    const snapshot=this.snapshot,generation=this.generation,connection=this.workspace.hass?.connection;if(this.busy||!snapshot?.recovery||(!keep&&!snapshot.recovery.can_finish)||!await this.confirm(keep?T.keep:T.finish,keep?T.keepHelp:T.finishHelp)||!this.active(generation,connection)||snapshot!==this.snapshot)return;
    this.busy=true;this.lock();try{const result=await this.client.recover(snapshot.baseline,keep);if(this.active(generation,connection)){this.adopt(result);this.q('[data-board-status]').textContent=keep?'Current settings retained':'Recorded Save completed';}}catch{if(this.active(generation,connection))this.report(T.unknown);}finally{this.busy=false;this.lock();}
  }
  async testConnection(board){
    if(this.busy||this.native?.busy||this.client.uncertain||!board.available||!this.settings.dialog.open||!this.workspace.isConnected||!this.snapshot?.boards.includes(board))return;const generation=this.generation,connection=this.workspace.hass?.connection;this.busy=true;this.lock();
    try{await this.workspace.hass.callWS({type:'vestahome/refresh',entry_id:board.entry_id});if(this.active(generation,connection)){this.q('[data-board-status]').textContent=T.testDone;this.q('[data-board-error]').textContent='';}}
    catch{if(this.active(generation,connection))this.report(T.testFailed);}finally{this.busy=false;this.lock();}
  }
}
