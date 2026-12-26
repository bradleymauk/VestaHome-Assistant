import {SharedSettingsTransport} from './shared-settings-transport.js';
import {createUuid} from './original-checkpoint.js';

export const SHARED_BOARD_TEXT=Object.freeze({
  unavailable:'Shared board settings are unavailable. Refresh after checking the HA connection and setup.',
  missing:'The original result is not available. The change has not been sent again.',session:'Return to the original HA connection to check this pending result.'
});
const T=SHARED_BOARD_TEXT;
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join()===keys.slice().sort().join();
const require=value=>{if(!value)throw Error(T.unavailable);};
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const counter=value=>typeof value==='string'&&/^[1-9][0-9]{0,18}$/.test(value)&&BigInt(value)<2n**63n;
const label=value=>typeof value==='string'&&value.length>0&&value.length<=100&&value.trim()===value&&!/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(value);
export function sharedBoardProfile(row){
  require(exact(row,['board','board_id','name','location','endpoint','device_type','provider','appearance','special_bit'])&&uuid(row.board)&&typeof row.board_id==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(row.board_id)&&label(row.name)&&label(row.location)&&row.provider==='Local'&&['Black','White'].includes(row.appearance));
  require(row.device_type==='Note'?row.special_bit==='Heart':row.device_type==='Flagship'&&['Heart','Degree'].includes(row.special_bit));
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
  require(snapshot.preferred===null||boards.some(row=>row.board===snapshot.preferred&&row.device_type==='Flagship'));require(new Set(value.available).size===value.available.length&&value.available.every(id=>ids.has(id)));
  const quiet=snapshot.quiet_hours;require(exact(quiet,['enabled','time_zone','days'])&&typeof quiet.enabled==='boolean'&&typeof quiet.time_zone==='string'&&/^[A-Za-z0-9_+/-]{1,128}$/.test(quiet.time_zone)&&!quiet.time_zone.includes('//')&&!quiet.time_zone.startsWith('/')&&!quiet.time_zone.endsWith('/')&&Array.isArray(quiet.days)&&quiet.days.length===7);
  for(const [day,row]of quiet.days.entries())require(exact(row,['day','enabled','start_minute','end_minute'])&&row.day===day&&typeof row.enabled==='boolean'&&[row.start_minute,row.end_minute].every(n=>Number.isInteger(n)&&n>=0&&n<1440)&&(!row.enabled||row.start_minute!==row.end_minute));
  return Object.freeze({...value,available:Object.freeze([...value.available]),snapshot:Object.freeze({...snapshot,boards:Object.freeze(boards),quiet_hours:Object.freeze({...quiet,days:Object.freeze(quiet.days.map(row=>Object.freeze({...row})))})})});
}
export class SharedBoardSettingsClient{
  constructor(getHass){this.transport=new SharedSettingsTransport(getHass,T.unavailable);this.current=null;this.pending=null;}
  close(){this.transport.retire();this.current=null;this.scope=null;this.registrations=null;this.canRegister=false;}
  call(op,fields={},scope){return this.transport.request({op,...fields},scope?.authority);}
  async refresh(){
    this.current=null;this.registrations=null;this.canRegister=false;const scope=this.capture({});this.scope=scope;
    const policy=await this.call('policy',{},scope);require(uuid(policy?.collection)&&this.scope===scope);
    const current=sharedBoardSettingsPage(await this.call('board_settings',{collection:policy.collection},scope),policy.collection);require(this.scope===scope&&this.sameConnection(scope));this.canRegister=policy.group===null||policy.role==='Admin';return this.current=current;
  }
  capture(fields){return Object.freeze({...fields,authority:this.transport.capture()});}
  sameConnection(pending){return this.transport.current(pending?.authority);}
  async initialize(){
    const current=this.current;require(!this.pending&&this.sameConnection(this.scope)&&current?.state==='uninitialized'&&current.can_initialize);
    return this.commit(this.capture({initialize:true,collection:current.collection}),
      'board_settings_initialize',{collection:current.collection,review:current.review,confirmed:true});
  }
  async synchronizeNative(previous,entry_id,native_revision,check){
    const current=this.current,scope=this.scope;
    require(!this.pending&&this.sameConnection(scope)&&current?.state==='ready'&&current.available.includes(previous.board));
    const review={entry_id,native_revision};
    const proposed=sharedBoardProfile(await this.call('board_settings_native',{...review,board:previous.board,collection:current.collection,revision:current.snapshot.revision},scope));
    check();
    require(this.current===current&&this.scope===scope&&this.sameConnection(scope)&&proposed.board===previous.board
      &&proposed.board_id===previous.board_id&&proposed.device_type===previous.device_type);
    if(stable(proposed)!==stable(previous))await this.save(proposed,review);
  }
  async save(profile,{entry_id,native_revision}){
    const current=this.current;require(!this.pending&&this.sameConnection(this.scope)&&current?.state==='ready'&&current.available.includes(profile.board));profile=sharedBoardProfile(profile);
    const previous=current.snapshot.boards.find(row=>row.board===profile.board);require(previous&&previous.board_id===profile.board_id&&JSON.stringify(previous)!==JSON.stringify(profile));
    const pending=this.propose(current,current.snapshot.boards.map(row=>row.board===profile.board?profile:row));
    return this.commit(pending,'board_settings_update',{collection:pending.collection,operation:pending.operation,revision:current.snapshot.revision,entry_id,native_revision,profile,confirmed:true});
  }
  propose(current,boards){return this.capture({operation:createUuid(),collection:current.collection,
    expected:Object.freeze({...current.snapshot,revision:String(BigInt(current.snapshot.revision)+1n),boards:Object.freeze(boards)})});}
  async commit(pending,op,fields){
    require(!this.pending&&this.sameConnection(pending));this.pending=pending;
    const scope=this.scope,result=this.verifyOriginal(await this.call(op,fields,pending),pending);
    this.pending=null;
    if(this.scope===scope){this.registrations=null;this.current=result;}
    return result;
  }
  verifyOriginal(raw,pending){
    require(this.pending===pending&&this.sameConnection(pending));
    const value=sharedBoardSettingsPage(raw,pending.collection);
    require(value.state==='ready'&&(pending.initialize||stable(value.snapshot)===stable(pending.expected)));
    return value;
  }
  async findBoards(){
    require(!this.pending&&this.sameConnection(this.scope)&&this.current?.state==='ready');
    const expected=this.current,policy=await this.call('policy');require(policy.collection===expected.collection&&(policy.group===null||policy.role==='Admin'));
    const result=sharedBoardRegistrationPage(await this.call('board_settings_candidates',{collection:expected.collection}),expected);
    require(this.current===expected&&this.sameConnection(this.scope));return this.registrations=result;
  }
  async register(candidate){
    const page=this.registrations,current=this.current;require(!this.pending&&page?.settings===current&&page.candidates.includes(candidate)&&this.sameConnection(this.scope));
    const pending=this.propose(current,[...current.snapshot.boards,candidate.profile].sort((a,b)=>a.board.localeCompare(b.board)));
    return this.commit(pending,'board_settings_register',{collection:pending.collection,operation:pending.operation,revision:current.snapshot.revision,board:candidate.profile.board,review:candidate.review,confirmed:true});
  }
  async original(){
    const pending=this.pending;require(pending);if(!this.sameConnection(pending))throw Error(T.session);
    const raw=await this.call(pending.initialize?'board_settings':'board_settings_original',{collection:pending.collection,...(pending.initialize?{}:{operation:pending.operation})},pending);
    if(raw===null)throw Error(T.missing);
    const result=this.verifyOriginal(raw,pending);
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
