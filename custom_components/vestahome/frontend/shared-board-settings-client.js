export const SHARED_BOARD_TEXT=Object.freeze({
  registrationTitle:'Register another board',registrationFind:'find additional boards',registrationReview:'Register this shared board?',registrationConfirm:'register board',
  registrationHelp:'Configure the physical board in Home Assistant, then find it here. Review its shared identity before registration. Afterward, associate a matching local board in VestaHome.',
  registrationReviewHelp:'Register this captured profile and its HA association. Existing boards, Quiet Hours, preferences and schedules are preserved.',
  registrationNone:'No additional boards are available. Check HA setup and resolve duplicate board names or Board IDs, then refresh.',registrationSaved:'Board registered. Connected computers can now associate a matching local board.',
  title:'Shared board settings',help:'Shared names, locations, connection addresses, colors and Bit choices are managed by Home Assistant. Monitoring, subscriptions and startup selection stay local.',
  unavailable:'Shared board settings are unavailable. Refresh after checking the HA connection and setup.',
  enable:'enable shared board settings',enableTitle:'Enable shared board settings?',enableHelp:'Register the current physical boards for shared configuration. This creates durable board identities without copying credentials, changing local preferences or publishing.',
  empty:'No physical boards have been registered for shared settings.',edit:'edit shared settings',apply:'apply to this HA board',applyTitle:'Apply shared board settings?',applyHelp:'Apply this revision to the explicitly associated HA board. Connection changes can reload that board. Local credentials, monitoring and subscriptions are preserved. Nothing is published.',
  save:'save shared settings',saveTitle:'Save shared board settings?',saveHelp:'This changes the shared configuration. Each computer applies it through its explicit board association. Quiet Hours and local preferences stay unchanged.',
  refresh:'refresh shared settings',original:'check original result',cancel:'cancel',confirm:'confirm',
  uncertain:'The outcome is not confirmed. Check the original result before making another change. Nothing will be sent again.',
  missing:'The original result is not available. The change has not been sent again.',session:'Return to the original HA connection to check this pending result.',
  saved:'Shared settings saved.',savedRefresh:'Shared settings saved. Refresh to review current configuration.',applied:'Shared settings applied.',needsCredentials:'Shared metadata saved. This board needs local credentials before it can connect.',
  name:'Name',boardId:'Board ID',address:'Address',color:'Color',bit:'Bit',location:'Location',invalid:'Review the name, location and connection address before saving.',unavailableBoard:'This shared board is currently unavailable.'
});
const T=SHARED_BOARD_TEXT;
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join()===keys.slice().sort().join();
const require=value=>{if(!value)throw Error(T.unavailable);};
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const counter=value=>typeof value==='string'&&/^[1-9][0-9]{0,18}$/.test(value)&&BigInt(value)<2n**63n;
const label=value=>typeof value==='string'&&value.length>0&&value.length<=100&&value.trim()===value&&!/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(value);
export function sharedBoardDraft(profile,values){
  const input=values.endpoint.trim(),bare=!input.includes('://');
  require(input.length<=2048&&!/[\s\\]/u.test(input)&&!input.endsWith(':')&&(!bare||!input.includes('/')));
  const url=new URL(bare?`http://${input}`:input);
  require(url.protocol==='http:'&&!url.username&&!url.password&&!url.search&&!url.hash&&url.pathname==='/');
  if(bare&&!input.includes(':'))url.port='7000';
  return sharedBoardProfile({...profile,...values,name:values.name.trim(),location:values.location.trim(),endpoint:url.origin});
}
export function sharedBoardProfile(row){
  require(exact(row,['board','board_id','name','location','endpoint','device_type','provider','appearance','special_bit'])&&uuid(row.board)&&typeof row.board_id==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(row.board_id)&&label(row.name)&&label(row.location)&&row.device_type==='Flagship'&&row.provider==='Local'&&['Black','White'].includes(row.appearance)&&['Heart','Degree'].includes(row.special_bit));
  const url=new URL(row.endpoint);require(url.protocol==='http:'&&!url.username&&!url.password&&!url.search&&!url.hash&&url.pathname==='/'&&url.origin===row.endpoint&&/^[a-z0-9.-]+$/.test(url.hostname)&&(!url.port||Number(url.port)>0));
  return Object.freeze({...row});
}
export function sharedBoardSettingsPage(value,collection){
  require(exact(value,['collection','state','snapshot','available','can_initialize','can_apply','review'])&&uuid(value.collection)&&value.collection===collection&&['uninitialized','ready'].includes(value.state)&&typeof value.can_initialize==='boolean'&&typeof value.can_apply==='boolean'&&Array.isArray(value.available)&&value.available.length<=256);
  if(value.state==='uninitialized'){require(value.snapshot===null&&!value.can_apply&&value.available.length===0&&typeof value.review==='string'&&/^[a-f0-9]{64}$/.test(value.review));return Object.freeze({...value,available:Object.freeze([])});}
  require(!value.can_initialize&&value.review===null);
  const snapshot=value.snapshot;require(exact(snapshot,['version','coordinator','history','collection','revision','boards','preferred','quiet_hours'])&&snapshot.version===2&&['coordinator','history'].every(key=>typeof snapshot[key]==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(snapshot[key]))&&snapshot.collection===collection&&counter(snapshot.revision)&&Array.isArray(snapshot.boards)&&snapshot.boards.length<=256);
  const boards=snapshot.boards.map(sharedBoardProfile),ids=new Set(),hardware=new Set(),names=new Set();let previous='';
  for(const row of boards){require(row.board>previous&&!ids.has(row.board)&&!hardware.has(row.board_id.toUpperCase())&&!names.has(row.name.toUpperCase()));previous=row.board;ids.add(row.board);hardware.add(row.board_id.toUpperCase());names.add(row.name.toUpperCase());}
  require(snapshot.preferred===null||ids.has(snapshot.preferred));require(new Set(value.available).size===value.available.length&&value.available.every(id=>ids.has(id)));
  const quiet=snapshot.quiet_hours;require(exact(quiet,['enabled','time_zone','days'])&&typeof quiet.enabled==='boolean'&&typeof quiet.time_zone==='string'&&/^[A-Za-z0-9_+/-]{1,128}$/.test(quiet.time_zone)&&!quiet.time_zone.includes('//')&&!quiet.time_zone.startsWith('/')&&!quiet.time_zone.endsWith('/')&&Array.isArray(quiet.days)&&quiet.days.length===7);
  for(const [day,row]of quiet.days.entries())require(exact(row,['day','enabled','start_minute','end_minute'])&&row.day===day&&typeof row.enabled==='boolean'&&[row.start_minute,row.end_minute].every(n=>Number.isInteger(n)&&n>=0&&n<1440)&&(!row.enabled||row.start_minute!==row.end_minute));
  return Object.freeze({...value,available:Object.freeze([...value.available]),snapshot:Object.freeze({...snapshot,boards:Object.freeze(boards),quiet_hours:Object.freeze({...quiet,days:Object.freeze(quiet.days.map(row=>Object.freeze({...row})))})})});
}
export class SharedBoardSettingsClient{
  constructor(getHass){this.getHass=getHass;this.epoch=0;this.current=null;this.pending=null;this.busy=false;}
  close(){this.epoch++;this.current=null;this.scope=null;this.registrations=null;this.canRegister=false;}
  async call(op,fields={}){
    const hass=this.getHass(),connection=hass?.connection,epoch=this.epoch;require(hass?.callWS&&connection&&connection.connected!==false);
    const response=await hass.callWS({type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,op,...fields})});
    require(epoch===this.epoch&&hass===this.getHass()&&connection===hass.connection&&connection.connected!==false&&exact(response,['payload'])&&typeof response.payload==='string'&&new TextEncoder().encode(response.payload).length<=262144);
    const decoded=JSON.parse(response.payload);require(exact(decoded,['version','result'])&&decoded.version===2);return decoded.result;
  }
  async refresh(){
    this.current=null;this.registrations=null;this.canRegister=false;const scope=this.capture({}),policy=await this.call('policy');require(uuid(policy?.collection)&&this.sameConnection(scope));
    const current=sharedBoardSettingsPage(await this.call('board_settings',{collection:policy.collection}),policy.collection);require(this.sameConnection(scope));this.scope=scope;this.canRegister=policy.group===null||policy.role==='Admin';return this.current=current;
  }
  capture(fields){const hass=this.getHass();return {...fields,hass,connection:hass.connection};}
  sameConnection(pending){const hass=this.getHass();return pending?.hass===hass&&pending?.connection===hass?.connection&&hass?.connection?.connected!==false;}
  async initialize(){
    const current=this.current;require(!this.pending&&this.sameConnection(this.scope)&&current?.state==='uninitialized'&&current.can_initialize);
    this.pending=this.capture({initialize:true,collection:current.collection,review:current.review});
    const result=sharedBoardSettingsPage(await this.call('board_settings_initialize',{collection:current.collection,review:current.review,confirmed:true}),current.collection);require(result.state==='ready');this.pending=null;return this.current=result;
  }
  async save(profile){
    const current=this.current;require(!this.pending&&this.sameConnection(this.scope)&&current?.state==='ready'&&current.available.includes(profile.board));sharedBoardProfile(profile);
    const previous=current.snapshot.boards.find(row=>row.board===profile.board);require(previous&&previous.board_id===profile.board_id&&JSON.stringify(previous)!==JSON.stringify(profile));
    this.pending=this.capture({operation:crypto.randomUUID(),collection:current.collection,revision:current.snapshot.revision,profile});
    const pending=this.pending;
    const result=sharedBoardSettingsPage(await this.call('board_settings_update',{collection:pending.collection,operation:pending.operation,revision:pending.revision,profile:pending.profile,confirmed:true}),pending.collection);
    this.validateOriginal(result,pending);this.pending=null;return this.current=result;
  }
  validateOriginal(value,pending){require(value?.state==='ready'&&BigInt(value.snapshot.revision)===BigInt(pending.revision)+1n);const row=value.snapshot.boards.find(row=>row.board===pending.profile.board);require(row&&Object.keys(pending.profile).every(key=>row[key]===pending.profile[key]));if(pending.registration){const expected={...pending.snapshot,revision:(BigInt(pending.revision)+1n).toString(),boards:[...pending.snapshot.boards,pending.profile].sort((a,b)=>a.board.localeCompare(b.board))};require(stable(value.snapshot)===stable(expected));}}
  async findBoards(){
    require(!this.pending&&this.sameConnection(this.scope)&&this.current?.state==='ready');
    const expected=this.current,policy=await this.call('policy');require(policy.collection===expected.collection&&(policy.group===null||policy.role==='Admin'));
    const result=sharedBoardRegistrationPage(await this.call('board_settings_candidates',{collection:expected.collection}),expected);
    require(this.current===expected&&this.sameConnection(this.scope));return this.registrations=result;
  }
  async register(candidate){
    const page=this.registrations,current=this.current;require(!this.pending&&page?.settings===current&&page.candidates.includes(candidate)&&this.sameConnection(this.scope));
    this.pending=this.capture({registration:true,operation:crypto.randomUUID(),collection:current.collection,revision:current.snapshot.revision,profile:candidate.profile,snapshot:current.snapshot,review:candidate.review});
    const pending=this.pending;
    const result=sharedBoardSettingsPage(await this.call('board_settings_register',{collection:pending.collection,operation:pending.operation,revision:pending.revision,board:pending.profile.board,review:pending.review,confirmed:true}),pending.collection);
    this.validateOriginal(result,pending);this.pending=null;this.registrations=null;return this.current=result;
  }
  async original(){
    const pending=this.pending;require(pending);if(!this.sameConnection(pending))throw Error(T.session);
    const raw=await this.call(pending.initialize?'board_settings':'board_settings_original',{collection:pending.collection,...(pending.initialize?{}:{operation:pending.operation})});
    if(raw===null)throw Error(T.missing);
    const result=sharedBoardSettingsPage(raw,pending.collection);
    if(pending.initialize)require(result.state==='ready');else this.validateOriginal(result,pending);
    this.pending=null;this.current=null;await this.refresh();return result;
  }
  async apply(board){const current=this.current;require(!this.pending&&this.sameConnection(this.scope)&&current?.state==='ready'&&current.can_apply&&current.available.includes(board));const value=await this.call('board_settings_apply',{collection:current.collection,board,revision:current.snapshot.revision,confirmed:true});require(exact(value,['collection','revision','application'])&&value.collection===current.collection&&value.revision===current.snapshot.revision&&['applied','saved_requires_credentials'].includes(value.application));return value.application;}
}

const ordered=value=>Array.isArray(value)?value.map(ordered):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(key=>[key,ordered(value[key])])):value;
const stable=value=>JSON.stringify(ordered(value));
export function sharedBoardRegistrationPage(value,settings){
  require(settings?.state==='ready'&&exact(value,['collection','revision','candidates'])&&value.collection===settings.collection&&value.revision===settings.snapshot.revision&&Array.isArray(value.candidates)&&value.candidates.length<=256);
  let previous='';const candidates=value.candidates.map(row=>{
    require(exact(row,['profile','review'])&&typeof row.review==='string'&&/^[a-f0-9]{64}$/.test(row.review));const profile=sharedBoardProfile(row.profile);
    require(profile.board>previous&&!settings.snapshot.boards.some(part=>part.board===profile.board));previous=profile.board;
    sharedBoardSettingsPage({...settings,snapshot:{...settings.snapshot,boards:[...settings.snapshot.boards,profile].sort((a,b)=>a.board.localeCompare(b.board))}},settings.collection);
    return Object.freeze({profile,review:row.review});
  });return Object.freeze({settings,candidates:Object.freeze(candidates)});
}
