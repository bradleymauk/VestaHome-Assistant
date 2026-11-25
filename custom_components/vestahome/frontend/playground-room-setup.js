import {areaPicker} from './area-picker.js';
import {BOARD_TEXT as B} from './board-management-text.js';
import {PlaygroundRoomClient} from './playground-room-client.js';
import {ROOM_TEXT as T} from './playground-room-text.js';

// Server entry options own completion; browser state never becomes assignment.
export class PlaygroundRoomSetup{
  constructor(workspace){this.workspace=workspace;this.client=new PlaygroundRoomClient(()=>workspace.hass);this.epoch=0;}
  check(){
    if(this.task||!this.workspace.hasAttribute('workspace')||!this.workspace.capabilities?.boards.some(row=>row.room_setup_required===true)||this.checkedConnection===this.workspace.hass?.connection)return this.task||Promise.resolve();
    this.checkedConnection=this.workspace.hass?.connection;
    return this.startRead();
  }
  startRead(){if(this.task)return this.task;const task=this.read().finally(()=>{if(this.task===task)this.task=null;});this.task=task;return task;}
  current(epoch,connection){return epoch===this.epoch&&this.workspace.isConnected&&connection===this.workspace.hass?.connection;}
  mount(host){
    if(this.host!==host){this.section?.remove();this.section=null;this.host=host;}
    if(this.client.busy)return this.lock();
    if(this.client.current)this.show(this.client.current,{apply:false});
    else if(this.workspace.capabilities?.boards.some(row=>row.room_setup_required===true))this.startRead();
  }
  unmount(){this.epoch++;this.checkedConnection=null;this.task=null;const uncertain=this.client.uncertain;this.client.invalidate();this.client=new PlaygroundRoomClient(()=>this.workspace.hass);this.client.uncertain=uncertain;this.select?.disposeAreaPicker?.();this.section?.remove();this.section=null;this.host=null;}
  async read(epoch=this.epoch,connection=this.workspace.hass?.connection){
    const work=this.client.read();this.lock();
    try{const value=await work;if(this.current(epoch,connection))this.show(value);}
    catch{if(this.current(epoch,connection)&&this.create()){this.error.textContent=T.unavailable;this.lock();}}
    finally{if(this.current(epoch,connection))this.lock();}
  }
  create(){
    if(this.section)return true;if(!this.host||this.host.isConnected===false)return false;
    const section=document.createElement('section'),heading=document.createElement('h3'),help=document.createElement('p'),label=document.createElement('label'),select=document.createElement('select'),error=document.createElement('p'),refresh=document.createElement('button');
    section.className='playground-room-setup';heading.textContent=T.title;help.textContent=T.help;help.className='text-secondary';label.textContent=B.area;label.append(select);error.className='error room-setup-error';error.setAttribute('role','alert');refresh.type='button';refresh.textContent=T.refresh;
    refresh.onclick=()=>this.read();const epoch=this.epoch,connection=this.workspace.hass?.connection;select.onchange=()=>{if(this.current(epoch,connection)&&this.section===section)return this.save();};section.append(heading,help,label,error,refresh);
    Object.assign(this,{section,select,error,refreshButton:refresh});this.host.insertBefore(section,this.host.firstChild||null);this.lock();return true;
  }
  show(value,{apply=true}={}){
    this.stale=false;
    if(!value.required)for(const board of this.workspace.capabilities?.boards||[])if(board.virtual)delete board.room_setup_required;
    if(apply&&value.settings)this.workspace.nativeRoomRefresh?.apply(value.settings);
    if(!value.required){this.select?.disposeAreaPicker?.();this.section?.remove();this.section=null;return;}
    if(!this.create())return;this.error.textContent='';this.select.disposeAreaPicker?.();
    const row=value.settings.boards.find(row=>row.entry_id===value.entry_id);
    this.select.replaceChildren(new Option(B.noArea,''),...value.settings.areas.map(area=>new Option(area.name,area.area_id)));this.select.value=row.area_id??'';
    const picker=areaPicker(this.select,{hass:this.workspace.hass,areas:value.settings.areas,label:B.area});this.select.after(picker);this.lock();
  }
  lock(){
    if(!this.section)return;
    const busy=this.client.busy;this.select.disabled=busy||this.stale||this.client.uncertain||!this.client.current?.required;this.select.syncAreaPicker?.();this.refreshButton.disabled=busy;
  }
  async save(){
    if(this.client.busy||this.stale||this.client.uncertain||!this.client.current?.required)return;
    const epoch=this.epoch,connection=this.workspace.hass?.connection;
    const work=this.client.assign(this.select.value||null);this.lock();
    try{const value=await work;if(this.current(epoch,connection))this.show(value);}
    catch{if(this.current(epoch,connection))this.error.textContent=T.uncertain;}
    finally{if(this.current(epoch,connection))this.lock();}
  }
  disconnect(){this.unmount();}
  registryChanged(){if(this.section&&!this.client.busy){this.stale=true;this.error.textContent=T.choicesChanged;this.lock();}}
}
