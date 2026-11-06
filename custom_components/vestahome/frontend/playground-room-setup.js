import {areaPicker} from './area-picker.js';
import {BOARD_TEXT as B} from './board-management-text.js';
import {dialogChrome,syncDialogChrome} from './dialog-chrome.js';
import {PlaygroundRoomClient} from './playground-room-client.js';
import {ROOM_TEXT as T} from './playground-room-text.js';

// Server entry options own completion; browser state never becomes assignment.
export class PlaygroundRoomSetup{
  constructor(workspace){this.workspace=workspace;this.client=new PlaygroundRoomClient(()=>workspace.hass);this.epoch=0;}
  check(){
    if(this.task||!this.workspace.hasAttribute('workspace')||!this.workspace.capabilities?.boards.some(row=>row.room_setup_required===true)||this.checkedConnection===this.workspace.hass?.connection)return this.task||Promise.resolve();
    this.checkedConnection=this.workspace.hass?.connection;
    const epoch=this.epoch,connection=this.workspace.hass?.connection;
    this.task=this.read(epoch,connection).finally(()=>{this.task=null;});return this.task;
  }
  current(epoch,connection){return epoch===this.epoch&&this.workspace.isConnected&&connection===this.workspace.hass?.connection;}
  async read(epoch=this.epoch,connection=this.workspace.hass?.connection){
    const work=this.client.read();this.lock();
    try{const value=await work;if(this.current(epoch,connection))this.show(value);}
    catch{if(this.current(epoch,connection)){this.create();this.error.textContent=T.unavailable;this.lock();}}
    finally{if(this.current(epoch,connection))this.lock();}
  }
  create(){
    if(this.dialog)return;
    const dialog=document.createElement('dialog'),heading=document.createElement('h2'),help=document.createElement('p'),label=document.createElement('label'),select=document.createElement('select'),error=document.createElement('p'),footer=document.createElement('footer');
    dialog.className='playground-room-setup';heading.textContent=T.title;help.textContent=T.help;label.textContent=B.area;label.append(select);error.className='error room-setup-error';error.setAttribute('role','alert');
    const later=document.createElement('button'),refresh=document.createElement('button'),save=document.createElement('button');later.textContent=T.later;later.dataset.later='';refresh.textContent=T.refresh;save.textContent=T.save;save.className='primary';later.type=refresh.type=save.type='button';footer.append(later,refresh,save);dialog.append(heading,help,label,error,footer);
    later.onclick=()=>dialog.close();refresh.onclick=()=>this.read();save.onclick=()=>this.save();
    dialog.onclose=()=>{select.disposeAreaPicker?.();dialog.remove();if(this.dialog===dialog)this.dialog=null;};
    Object.assign(this,{dialog,select,error,later,refreshButton:refresh,saveButton:save});
    this.workspace.shadowRoot.append(dialog);dialogChrome(dialog,'[data-later]');dialog.showModal();this.lock();
  }
  show(value){
    this.stale=false;
    if(value.settings)this.workspace.nativeRoomRefresh?.apply(value.settings);
    if(!value.required){for(const board of this.workspace.capabilities?.boards||[])if(board.virtual)delete board.room_setup_required;this.dialog?.close();return;}
    this.create();this.error.textContent='';
    const row=value.settings.boards.find(row=>row.entry_id===value.entry_id);
    this.select.replaceChildren(new Option(B.noArea,''),...value.settings.areas.map(area=>new Option(area.name,area.area_id)));this.select.value=row.area_id??'';
    const picker=areaPicker(this.select,{hass:this.workspace.hass,areas:value.settings.areas,label:B.area});this.select.after(picker);this.lock();picker.querySelector('button')?.focus();
  }
  lock(){
    if(!this.dialog)return;
    const busy=this.client.busy;this.select.disabled=busy||!this.client.current?.required;this.select.syncAreaPicker?.();this.saveButton.disabled=busy||this.stale||this.client.uncertain||!this.client.current?.required;this.later.disabled=busy;this.refreshButton.disabled=busy;syncDialogChrome(this.dialog,'[data-later]');
  }
  async save(){
    if(this.client.busy||this.stale||this.client.uncertain||!this.client.current?.required)return;
    const epoch=this.epoch,connection=this.workspace.hass?.connection;
    const work=this.client.assign(this.select.value||null);this.lock();
    try{const value=await work;if(this.current(epoch,connection))this.show(value);}
    catch{if(this.current(epoch,connection))this.error.textContent=T.uncertain;}
    finally{if(this.current(epoch,connection))this.lock();}
  }
  disconnect(){this.epoch++;this.checkedConnection=null;this.client.invalidate();this.dialog?.close();}
  registryChanged(){if(this.dialog?.open&&!this.client.busy){this.stale=true;this.error.textContent=T.choicesChanged;this.lock();}}
}
