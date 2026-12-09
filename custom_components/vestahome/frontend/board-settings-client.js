// HA-owned metadata only: never browser storage, board I/O or a sync protocol.
const identity=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
export const BOARD_POLL_INTERVAL=Object.freeze({minimum:5,maximum:180,initial:30,increment:15});
export const validBoardPollInterval=value=>Number.isInteger(value)&&value>=BOARD_POLL_INTERVAL.minimum&&value<=BOARD_POLL_INTERVAL.maximum;
const withBit=(row,keys,management=false)=>{
  if(!row||typeof row!=='object'||Array.isArray(row))return false;
  const optional=['special_bit','board_id','origin','subscribe_to_updates','product'];
  if(management)optional.push('poll_interval_minutes','visible');
  return exact(row,[...keys,...optional.filter(key=>Object.hasOwn(row,key))])
    &&(!Object.hasOwn(row,'product')||row.product==='Note'&&row.virtual===false&&row.special_bit!=='Degree')
    &&(!Object.hasOwn(row,'visible')||typeof row.visible==='boolean')
    &&(!Object.hasOwn(row,'special_bit')||['Heart','Degree'].includes(row.special_bit))
    &&(!Object.hasOwn(row,'board_id')||typeof row.board_id==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(row.board_id))
    &&(!Object.hasOwn(row,'origin')||typeof row.origin==='string'&&row.origin.length<=2048)
    &&(!Object.hasOwn(row,'subscribe_to_updates')||typeof row.subscribe_to_updates==='boolean')
    &&(!Object.hasOwn(row,'poll_interval_minutes')||row.virtual===false&&validBoardPollInterval(row.poll_interval_minutes));
};
const codes=new Set(['settings_unavailable','settings_busy','settings_closed','invalid_board_settings','stale_board_settings','board_settings_changed','board_settings_limit','unauthorized']);
export const boardSettingsFailureCode=code=>codes.has(code)?code:'settings_unavailable';
const failure=code=>Object.assign(new Error('Board settings were not confirmed. Reload before saving again.'),{code:boardSettingsFailureCode(code)});
export function boardSettingsSnapshot(value){
  if(!exact(value,['version','revision','preferred_entry_id','boards'])||value.version!==1||typeof value.revision!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(value.revision)||BigInt(value.revision)>9223372036854775807n||(value.preferred_entry_id!==null&&!identity(value.preferred_entry_id))||!Array.isArray(value.boards)||value.boards.length>256)throw failure('invalid_board_settings');
  const seen=new Set();
  const boards=value.boards.map(row=>{
    if(!withBit(row,['entry_id','name','virtual','available','appearance'])||!identity(row.entry_id)||seen.has(row.entry_id)||typeof row.name!=='string'||[...row.name].length>256||typeof row.virtual!=='boolean'||typeof row.available!=='boolean'||(row.appearance!==null&&!['Black','White'].includes(row.appearance)))throw failure('invalid_board_settings');
    seen.add(row.entry_id);return Object.freeze({...row});
  });
  return Object.freeze({...value,boards:Object.freeze(boards)});
}
export function boardManagementSnapshot(value){
  if(!exact(value,['version','revision','preferred_entry_id','boards','areas','baseline','recovery'])||value.version!==2||!Array.isArray(value.boards)||!Array.isArray(value.areas)||value.areas.length>1024||typeof value.baseline!=='string'||!/^[a-f0-9]{64}$/.test(value.baseline))throw failure('invalid_board_settings');
  const native=row=>{if(!withBit(row,['entry_id','name','virtual','device_id','area_id','polling','available','appearance'],true)||typeof row.polling!=='boolean'||(row.device_id!==null&&!identity(row.device_id))||(row.area_id!==null&&!identity(row.area_id))||(row.device_id===null&&row.area_id!==null))throw failure('invalid_board_settings');return Object.freeze({...row});};
  const base=boardSettingsSnapshot({version:1,revision:value.revision,preferred_entry_id:value.preferred_entry_id,boards:value.boards.map(row=>({entry_id:row.entry_id,name:row.name,virtual:row.virtual,available:row.available,appearance:row.appearance}))});
  const seen=new Set(),areas=value.areas.map(row=>{if(!exact(row,['area_id','name'])||!identity(row.area_id)||seen.has(row.area_id)||typeof row.name!=='string'||[...row.name].length>256)throw failure('invalid_board_settings');seen.add(row.area_id);return Object.freeze({...row});});
  let recovery=null;
  if(value.recovery!==null){
    const review=value.recovery;if(!exact(review,['can_finish','requested'])||typeof review.can_finish!=='boolean'||!exact(review.requested,['preferred_entry_id','boards'])||!Array.isArray(review.requested.boards)||review.requested.boards.length>256||(review.requested.preferred_entry_id!==null&&!identity(review.requested.preferred_entry_id)))throw failure('invalid_board_settings');
    const ids=new Set(),boards=review.requested.boards.map(row=>{if(!withBit(row,['entry_id','name','virtual','device_id','area_id','polling','appearance'],true))throw failure('invalid_board_settings');const admitted=native({...row,available:false});if(!identity(row.entry_id)||ids.has(row.entry_id)||typeof row.name!=='string'||[...row.name].length>256||typeof row.virtual!=='boolean'||!['Black','White'].includes(row.appearance))throw failure('invalid_board_settings');ids.add(row.entry_id);return admitted;});
    recovery=Object.freeze({can_finish:review.can_finish,requested:Object.freeze({...review.requested,boards:Object.freeze(boards)})});
  }
  return Object.freeze({...base,version:2,boards:Object.freeze(value.boards.map(native)),areas:Object.freeze(areas),baseline:value.baseline,recovery});
}
export class BoardSettingsClient {
  constructor(getHass,{management=false}={}){this.getHass=getHass;this.management=management;this.generation=0;this.busy=false;this.uncertain=false;}
  invalidate(){this.generation++;}
  async request(action,settings){
    const reading=action==='read'||action==='read_workspace';
    if(this.busy||(action==='save'&&this.uncertain))throw failure('settings_busy');
    const hass=this.getHass(),connection=hass?.connection,generation=++this.generation;
    const actor=hass?.user?.id,admin=hass?.user?.is_admin;
    const current=()=>{
      const latest=this.getHass();
      return generation===this.generation&&connection===latest?.connection
        &&actor===latest?.user?.id&&admin===latest?.user?.is_admin;
    };
    if(!connection)throw failure('settings_unavailable');
    if(this.management&&(!actor||admin!==true))throw failure('unauthorized');
    const command={type:this.management?'vestahome/board_management':'vestahome/board_settings',action,...(!reading?{settings:JSON.stringify(settings)}:{})};
    this.busy=true;if(!reading)this.uncertain=true;
    let replied=false;
    try{
      const reply=await hass.callWS(command);
      replied=true;
      if(!current())throw failure('board_settings_changed');
      if(action==='read_workspace'){
        if(!exact(reply,['boards','note']))throw failure('invalid_board_settings');
        const boards=boardManagementSnapshot(reply.boards);
        this.uncertain=Boolean(boards.recovery);
        return {boards,note:reply.note};
      }
      const admitted=(this.management?boardManagementSnapshot:boardSettingsSnapshot)(reply);this.uncertain=Boolean(admitted.recovery);return admitted;
    }catch(error){
      if(!this.management&&action==='save'&&!replied&&['invalid_board_settings','stale_board_settings','board_settings_changed','board_settings_limit','unauthorized','settings_closed','settings_busy'].includes(error?.code)&&current())this.uncertain=false;
      throw failure(typeof error?.code==='string'?error.code:'settings_unavailable');
    }finally{this.busy=false;}
  }
  read(){return this.request('read');}
  readWorkspace(){return this.request('read_workspace');}
  save(settings){return this.request('save',settings);}
  recover(baseline,keepCurrent=false){return this.request(keepCurrent?'keep_current':'finish',{baseline,confirm:true});}
}
