import {SharedBoardSettingsClient,sharedBoardDraft} from './shared-board-settings-client.js';

export function changedNativeBoards(snapshot,draft){
  if(snapshot.version!==2)return [];
  return snapshot.boards.filter(row=>!row.virtual&&(
    ['name','area_id','origin','special_bit'].some(key=>{
      const after=draft.native_after.find(value=>value.entry_id===row.entry_id);
      return (key==='special_bit'?after?.[key]||'Heart':after?.[key])!==(key==='special_bit'?row[key]||'Heart':row[key]);
    })||draft.appearances.find(value=>value.entry_id===row.entry_id)?.appearance!==row.appearance
  )).map(row=>row.entry_id);
}

// Normal setup/edit owns user input. Shared configuration derives credential-free
// metadata from its confirmed native result, using existing receipted operations.
export class NativeBoardMetadataSync{
  constructor(getHass){this.getHass=getHass;this.client=new SharedBoardSettingsClient(getHass);}
  close(){this.client.close();}
  async synchronize(snapshot,check){
    const client=this.client;
    check();
    const status=await this.getHass().callWS({type:'vestahome/library',action:'status'});check();
    if(status.connected!==true)return;
    if(status.state!=='ready')throw new Error('Library is unavailable.');
    check();if(client.pending){await client.original();check();}
    await client.refresh();check();
    // Until shared settings are explicitly initialized there is no shared
    // profile to update. The confirmed native edit remains authoritative; do
    // not initialize shared policy implicitly or misreport that save as lost.
    if(client.current.state==='uninitialized')return;
    const collection=client.current.collection;
    await client.call('targets_activate',{collection});check();
    await client.refresh();check();
    if(client.current.collection!==collection)throw new Error('Library changed.');
    for(let count=0;count<=256;count++){
      const page=await client.findBoards();check();
      if(!page.candidates.length)break;
      if(count===256)throw new Error('Shared board registration changed.');
      await client.register(page.candidates[0]);check();
    }
    for(const native of snapshot.boards.filter(row=>!row.virtual)){
      check();const matches=client.current.snapshot.boards.filter(row=>row.board_id.toUpperCase()===native.board_id.toUpperCase());
      if(matches.length!==1)throw new Error('Shared board identity is unavailable.');
      const profile=matches[0],location=snapshot.areas.find(row=>row.area_id===native.area_id)?.name||'Not set';
      const proposed=sharedBoardDraft(profile,{name:native.name,location,endpoint:native.origin,appearance:native.appearance,special_bit:native.special_bit||'Heart'});
      if(Object.keys(proposed).some(key=>proposed[key]!==profile[key])){await client.save(proposed);check();}
    }
  }
}
