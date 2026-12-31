import {BoardSettingsClient} from './board-settings-client.js';
import {boardDisplayName,visibleConfiguredTargets,workspaceTargets} from './board-identity.js';
import {BOARD_TEXT as T} from './board-management-text.js';

export class NativeRoomRefresh{
  constructor(workspace){this.workspace=workspace;this.client=new BoardSettingsClient(()=>workspace.hass);this.epoch=0;this.pending=false;}
  changed(previous,next){
    if(previous?.connection!==next?.connection||!['devices','areas','floors'].some(key=>previous?.[key]!==next?.[key]))return;
    const workspace=this.workspace;
    if(!workspace.isConnected||!workspace.capabilities)return;
    this.registryRevision=(this.registryRevision??0)+1;
    for(const board of visibleConfiguredTargets(workspace.capabilities)){
      const saved=workspace.boardSettings?.boards.find(row=>row.entry_id===board.entry_id),device=saved?.device_id?next.devices?.[saved.device_id]:null;
      if(device?.config_entries?.includes(board.entry_id)&&(!device.identifiers?.length||
        device.identifiers.some(([domain,id])=>domain==='vestahome'&&id===board.entry_id)))board.area_id=device.area_id??null;
    }
    workspace.updatePicker?.();
    const targets=workspaceTargets(workspace);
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
    if(workspace.settingsPanel?.dialog?.open&&changed&&!panel.busy&&!panel.editing&&!panel.client?.uncertain&&!panel.dirty()){
      panel.adopt(snapshot);
      return;
    }
    if(panel)panel.updateMetadata(snapshot);else workspace.boardSettings=snapshot;
    workspace.applyBoardAppearance?.();
    if(workspace.settingsPanel?.dialog?.open&&changed&&!panel.busy&&!panel.client?.uncertain)
      panel.q('[data-board-status]').textContent=T.roomsChanged;
  }
  // HA admits one Board Settings request per connection. A save can announce
  // its commit before its reply arrives. Keep those notifications off the wire
  // until the panel has finished, including its authoritative readback.
  beginSave(){
    const owner={
      draining:this.task,
      beforeRead:()=>{if(this.save===owner)this.pending=false;},
      release:()=>{
        if(this.save!==owner)return;
        this.save=null;
        if(this.pending)void this.refresh();
      }
    };
    this.save=owner;
    return owner;
  }
  refresh(){
    if(!this.workspace.isConnected||!this.workspace.capabilities)return Promise.resolve();
    this.pending=true;
    if(this.save)return Promise.resolve();
    if(this.task)return this.task;
    const epoch=this.epoch,connection=this.workspace.hass?.connection;
    const task=(async()=>{
      while(this.pending&&!this.save&&epoch===this.epoch&&this.workspace.isConnected){
        this.pending=false;
        const registry=this.registryRevision,before=this.workspace.boardSettings,panel=this.workspace.settingsPanel?.boards,generation=panel?.generation;
        try{
          const value=await this.client.readWorkspace();
          if(registry===this.registryRevision&&epoch===this.epoch&&connection===this.workspace.hass?.connection&&before===this.workspace.boardSettings&&
            panel===this.workspace.settingsPanel?.boards&&generation===panel?.generation&&!panel?.busy)this.apply(value);
        }catch{/* A later registry event or explicit Settings refresh retries this read only. */}
      }
    })().finally(()=>{if(this.task!==task)return;this.task=null;if(this.pending&&this.workspace.isConnected)this.refresh();});
    this.task=task;return task;
  }
  disconnect(){this.epoch++;this.pending=false;this.save=null;this.client.invalidate();this.task=null;this.client=new BoardSettingsClient(()=>this.workspace.hass);}
}
