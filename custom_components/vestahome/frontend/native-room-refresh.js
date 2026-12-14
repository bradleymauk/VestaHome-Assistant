import {BoardSettingsClient} from './board-settings-client.js';
import {boardDisplayName,visibleConfiguredTargets} from './board-identity.js';
import {noteBoardIdentity} from './note-board-settings.js';
import {ROOM_TEXT as T} from './playground-room-text.js';

export class NativeRoomRefresh{
  constructor(workspace){this.workspace=workspace;this.client=new BoardSettingsClient(()=>workspace.hass);this.epoch=0;this.pending=false;}
  changed(previous,next){
    if(previous?.connection!==next?.connection||!['devices','areas','floors'].some(key=>previous?.[key]!==next?.[key]))return;
    const workspace=this.workspace;
    if(!workspace.isConnected||!workspace.capabilities)return;
    workspace.initialRoomSetup?.registryChanged();
    for(const board of workspace.capabilities?.boards||[]){
      const saved=workspace.boardSettings?.boards.find(row=>row.entry_id===board.entry_id),device=saved?.device_id?next.devices?.[saved.device_id]:null;
      if(device?.config_entries?.includes(board.entry_id))board.area_id=device.area_id??null;
    }
    workspace.updatePicker?.();
    const targets=visibleConfiguredTargets(workspace.capabilities);
    if(workspace.notePlayground?.available)targets.push(noteBoardIdentity(workspace.notePlayground.snapshot));
    if(workspace.settingsPanel?.dialog?.open&&targets.some(board=>boardDisplayName(board,previous)!==boardDisplayName(board,next))){
      workspace.settingsPanel.boards?.syncNativeLabels?.();
      workspace.settingsPanel.homeAssistant?.syncNativeLabels?.();
    }
    return this.refresh();
  }
  apply(snapshot){
    const workspace=this.workspace,panel=workspace.settingsPanel?.boards;
    if(!workspace.capabilities||snapshot.recovery)return;
    const previous=panel?.snapshot;
    const changed=previous&&(
      previous.baseline!==snapshot.baseline||previous.revision!==snapshot.revision||
      previous.preferred_entry_id!==snapshot.preferred_entry_id||
      JSON.stringify([previous.boards,previous.areas,previous.recovery])!==
      JSON.stringify([snapshot.boards,snapshot.areas,snapshot.recovery])
    );
    if(workspace.settingsPanel?.dialog?.open&&changed&&!panel.busy&&!panel.dirty()){
      panel.adopt(snapshot);
      return;
    }
    workspace.boardSettings=snapshot;panel?.updateMetadata(snapshot);workspace.applyBoardAppearance?.();
    if(workspace.settingsPanel?.dialog?.open&&changed&&!panel.busy)
      panel.q('[data-board-status]').textContent=T.changed;
  }
  refresh(){
    if(!this.workspace.isConnected||!this.workspace.capabilities)return Promise.resolve();
    this.pending=true;
    if(this.task)return this.task;
    const epoch=this.epoch,connection=this.workspace.hass?.connection;
    const task=(async()=>{
      while(this.pending&&epoch===this.epoch&&this.workspace.isConnected){
        this.pending=false;
        try{const value=await this.client.read();if(epoch===this.epoch&&connection===this.workspace.hass?.connection)this.apply(value);}catch{/* A later registry event or explicit Settings refresh retries this read only. */}
      }
    })().finally(()=>{if(this.task!==task)return;this.task=null;if(this.pending&&this.workspace.isConnected)this.refresh();});
    this.task=task;return task;
  }
  disconnect(){this.epoch++;this.pending=false;this.client.invalidate();this.task=null;this.client=new BoardSettingsClient(()=>this.workspace.hass);}
}
