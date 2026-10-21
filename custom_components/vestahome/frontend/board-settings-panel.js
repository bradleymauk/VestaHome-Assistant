import {UI_LABELS} from './shared-labels.js';
import {BoardSettingsClient} from './board-settings-client.js';

const NOT_CONFIRMED='Board settings were not confirmed. Refresh board settings before saving again. Do not publish to repair Settings.';
export class BoardSettingsPanel {
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.client=new BoardSettingsClient(()=>this.workspace.hass);
    this.host=settings.q('[data-board-settings]');this.generation=0;this.busy=false;this.snapshot=null;this.inputs=new Map();
    this.host.innerHTML=`<form><div data-board-rows></div><label>${UI_LABELS.StartupBoardSelected}<select data-preferred></select></label>
      <p>Appearance is saved separately for each board. The startup default is used only when opening without an explicit board; saving does not switch the current editor or publish. WPF synchronization is not connected yet.</p>
      <p data-board-error class="error" role="alert"></p><p data-board-status role="status"></p>
      <footer><button type="button" data-board-refresh>Refresh</button><button type="button" data-board-cancel>${UI_LABELS.Cancel}</button><button type="submit" data-board-save class="primary">${UI_LABELS.Save}</button></footer></form>`;
    this.q('form').onsubmit=event=>{event.preventDefault();this.save();};
    this.q('form').oninput=()=>{this.q('[data-board-status]').textContent='';this.q('[data-board-error]').textContent=this.client.uncertain?NOT_CONFIRMED:'';};
    this.q('[data-board-refresh]').onclick=()=>this.open();this.q('[data-board-cancel]').onclick=()=>settings.close();
    this.lock();
  }
  q(selector){return this.host.querySelector(selector);}
  active(generation,connection){return generation===this.generation&&this.settings.dialog.open&&this.workspace.isConnected&&connection===this.workspace.hass?.connection;}
  close(){this.generation++;this.client.invalidate();this.snapshot=null;this.inputs.clear();this.q('[data-board-rows]').replaceChildren();this.q('[data-preferred]').replaceChildren();this.q('[data-board-error]').textContent='';this.q('[data-board-status]').textContent='';}
  lock(){
    const disabled=this.busy||!this.snapshot;
    for(const input of this.inputs.values())input.disabled=disabled;
    this.q('[data-preferred]').disabled=disabled;
    this.q('[data-board-save]').disabled=disabled||this.client.uncertain;
    this.q('[data-board-save]').title=this.busy?'Wait for the current settings request.':!this.snapshot||this.client.uncertain?'Refresh board settings before saving.':'Save board settings in Home Assistant.';
    this.q('[data-board-refresh]').disabled=this.busy;
  }
  async open(){
    const generation=++this.generation,connection=this.workspace.hass?.connection;
    this.busy=true;this.snapshot=null;this.lock();this.q('[data-board-error]').textContent='';this.q('[data-board-status]').textContent='Loading board settings…';
    try{const value=await this.client.read();if(this.active(generation,connection)){this.adopt(value);this.q('[data-board-status]').textContent='';}}
    catch{if(this.active(generation,connection)){this.snapshot=null;this.q('[data-board-error]').textContent=NOT_CONFIRMED;this.q('[data-board-status]').textContent='';}}
    finally{if(generation===this.generation){this.busy=false;this.lock();}}
  }
  adopt(value){
    this.snapshot=value;this.inputs.clear();const rows=[];
    for(const board of value.boards){
      const label=document.createElement('label'),name=document.createElement('span'),input=document.createElement('select');
      name.textContent=board.name+(board.available?'':' · Unavailable');
      input.append(new Option(UI_LABELS.ColorBlack,'Black'),new Option(UI_LABELS.ColorWhite,'White'));
      input.value=board.appearance??this.settings.current.finish;input.setAttribute('aria-label',`${board.name} · ${UI_LABELS.BoardAppearanceLabel}`);
      label.append(name,input);rows.push(label);this.inputs.set(board.entry_id,input);
    }
    if(!rows.length){const empty=document.createElement('p');empty.textContent='No configured boards. Add a board in Home Assistant.';rows.push(empty);}
    this.q('[data-board-rows]').replaceChildren(...rows);
    const options=[new Option('No preferred board',''),...value.boards.map(board=>new Option(board.name+(board.available?'':' · Unavailable'),board.entry_id))];
    if(value.preferred_entry_id&&!value.boards.some(board=>board.entry_id===value.preferred_entry_id))options.push(new Option('Unavailable board (not configured)',value.preferred_entry_id));
    this.q('[data-preferred]').replaceChildren(...options);this.q('[data-preferred]').value=value.preferred_entry_id??'';
    this.workspace.boardSettings=value;this.workspace.applyBoardAppearance?.();this.workspace.update();this.workspace.renderPreview?.();
  }
  async save(){
    if(this.busy||!this.snapshot||this.client.uncertain)return;
    const generation=++this.generation,connection=this.workspace.hass?.connection;
    let draft;
    try{draft={revision:this.snapshot.revision,preferred_entry_id:this.q('[data-preferred]').value||null,appearances:this.snapshot.boards.map(board=>({entry_id:board.entry_id,appearance:this.inputs.get(board.entry_id).value}))};}
    catch{this.client.uncertain=true;this.q('[data-board-error]').textContent=NOT_CONFIRMED;this.lock();return;}
    this.busy=true;this.lock();this.q('[data-board-error]').textContent='';this.q('[data-board-status]').textContent='Saving board settings…';
    try{const result=await this.client.save(draft);if(this.active(generation,connection)){this.workspace.stopPreview?.();this.workspace.stopCurrentMotion();this.adopt(result);this.workspace.startCurrentMotion();this.q('[data-board-status]').textContent='Saved in Home Assistant. WPF synchronization is not connected yet.';}}
    catch{if(this.active(generation,connection)){this.client.uncertain=true;this.q('[data-board-error]').textContent=NOT_CONFIRMED;this.q('[data-board-status]').textContent='';}}
    finally{if(generation===this.generation){this.busy=false;this.lock();}}
  }
}
