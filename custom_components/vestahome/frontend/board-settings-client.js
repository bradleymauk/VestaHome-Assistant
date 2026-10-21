// HA-owned metadata only: never browser storage, board I/O or a sync protocol.
const identity=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
const codes=new Set(['settings_unavailable','settings_busy','settings_closed','invalid_board_settings','stale_board_settings','board_settings_changed','board_settings_limit','unauthorized']);
const failure=code=>Object.assign(new Error('Board settings were not confirmed. Reload before saving again.'),{code:codes.has(code)?code:'settings_unavailable'});
export function boardSettingsSnapshot(value){
  if(!exact(value,['version','revision','preferred_entry_id','boards'])||value.version!==1||typeof value.revision!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(value.revision)||BigInt(value.revision)>9223372036854775807n||(value.preferred_entry_id!==null&&!identity(value.preferred_entry_id))||!Array.isArray(value.boards)||value.boards.length>256)throw failure('invalid_board_settings');
  const seen=new Set();
  const boards=value.boards.map(row=>{
    if(!exact(row,['entry_id','name','virtual','available','appearance'])||!identity(row.entry_id)||seen.has(row.entry_id)||typeof row.name!=='string'||[...row.name].length>256||typeof row.virtual!=='boolean'||typeof row.available!=='boolean'||(row.appearance!==null&&!['Black','White'].includes(row.appearance)))throw failure('invalid_board_settings');
    seen.add(row.entry_id);return Object.freeze({...row});
  });
  return Object.freeze({...value,boards:Object.freeze(boards)});
}
export class BoardSettingsClient {
  constructor(getHass){this.getHass=getHass;this.generation=0;this.busy=false;this.uncertain=false;}
  invalidate(){this.generation++;}
  async request(action,settings){
    if(this.busy||(action==='save'&&this.uncertain))throw failure('settings_busy');
    const hass=this.getHass(),connection=hass?.connection,generation=++this.generation;
    if(!connection)throw failure('settings_unavailable');
    const command={type:'vestahome/board_settings',action,...(action==='save'?{settings:JSON.stringify(settings)}:{})};
    this.busy=true;if(action==='save')this.uncertain=true;
    let replied=false;
    try{
      const reply=await hass.callWS(command);
      replied=true;
      if(generation!==this.generation||connection!==this.getHass()?.connection)throw failure('board_settings_changed');
      const admitted=boardSettingsSnapshot(reply);this.uncertain=false;return admitted;
    }catch(error){
      if(action==='save'&&!replied&&['invalid_board_settings','stale_board_settings','board_settings_changed','board_settings_limit','unauthorized','settings_closed','settings_busy'].includes(error?.code)&&generation===this.generation&&connection===this.getHass()?.connection)this.uncertain=false;
      throw failure(typeof error?.code==='string'?error.code:'settings_unavailable');
    }finally{this.busy=false;}
  }
  read(){return this.request('read');}
  save(settings){return this.request('save',settings);}
}
