import test from 'node:test';
import assert from 'node:assert/strict';
import {NativeRoomRefresh} from '../../custom_components/vestahome/frontend/native-room-refresh.js';

const settings=(area=null)=>({version:2,revision:'0',baseline:'a'.repeat(64),preferred_entry_id:null,boards:[{entry_id:'virtual',name:'Playground',virtual:true,device_id:'device',area_id:area,polling:false,available:true,appearance:'Black'}],areas:[{area_id:'office',name:'Office'}],recovery:null});
const deferred=()=>{let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};};

test('Room/floor metadata refresh coalesces events and does not replace dirty Settings fields',async()=>{
 const held=deferred(),status={textContent:''};let reads=0,adopted=0,updated=0;
 const connection={},workspace={isConnected:true,capabilities:{boards:[{entry_id:'virtual'}]},hass:{connection,user:{id:'admin',is_admin:true},devices:{},areas:{},floors:{},callWS:async()=>{reads++;return reads===1?held.promise:{boards:settings('office'),note:null};}},
  settingsPanel:{dialog:{open:true},boards:{snapshot:settings(),busy:false,dirty:()=>true,adopt:()=>adopted++,updateMetadata:()=>updated++,q:()=>status}},updatePicker(){}};
 const refresh=new NativeRoomRefresh(workspace),first=refresh.refresh();refresh.refresh();held.resolve({boards:settings('office'),note:null});await first;
 assert.equal(reads,2);assert.equal(adopted,0);assert.equal(updated,2);assert.match(status.textContent,/Cancel edits and refresh/);
 const previous=workspace.hass;workspace.hass={...previous,floors:{renamed:{name:'Renamed floor'}}};await refresh.changed(previous,workspace.hass);assert.equal(reads,3);
});

test('Both products adopt room changes immediately and an older reply cannot revert them',async()=>{
 const first=deferred(),second=deferred(),seen=[],applied=[];
 const flagship={entry_id:'virtual',area_id:'old'},note={entry_id:'physical',product:'Note',area_id:'old'};
 const before=settings('old');before.boards.push({...before.boards[0],...note,virtual:false,device_id:'note'});
 let calls=0;
 const workspace={isConnected:true,capabilities:{boards:[flagship],note_boards:[note]},boardSettings:before,
  hass:{connection:{},user:{id:'admin',is_admin:true},callWS:()=>++calls===1?first.promise:second.promise},
  updatePicker:()=>seen.push([flagship.area_id,note.area_id]),settingsPanel:{boards:{updateMetadata:value=>applied.push(value)}}};
 const refresh=new NativeRoomRefresh(workspace);
 const changed=area_id=>{
  const prior=workspace.hass;
  workspace.hass={...prior,devices:{device:{config_entries:['virtual'],area_id},note:{config_entries:['physical'],area_id}}};
  return refresh.changed(prior,workspace.hass);
 };
 const read=changed('office');changed(null);
 assert.deepEqual(seen,[['office','office'],[null,null]]);
 first.resolve({boards:before,note:null});await new Promise(resolve=>setImmediate(resolve));
 assert.equal(calls,2);assert.equal(applied.length,0);
 second.resolve({boards:{...before,boards:before.boards.map(row=>({...row,area_id:null}))},note:null});
 await read;assert.equal(applied.length,1);assert.deepEqual(applied[0].boards.map(row=>row.area_id),[null,null]);
});

test('Retired metadata reads cannot apply to a new workspace connection',async()=>{
 const held=deferred();let applied=0;const workspace={isConnected:true,capabilities:{boards:[]},hass:{connection:{},user:{id:'admin',is_admin:true},callWS:()=>held.promise},settingsPanel:{boards:{updateMetadata:()=>applied++}}};
 const refresh=new NativeRoomRefresh(workspace),read=refresh.refresh();refresh.disconnect();workspace.hass={connection:{}};held.resolve({boards:settings(),note:null});await read;assert.equal(applied,0);
});

test('A device alias updates labels and an unchanged settings reply leaves the editor mounted',async()=>{
 const connection={},alias={identifiers:[['vestahome','virtual']],name_by_user:'Renamed device'};
 const seen=[],before=settings('office');
 const workspace={isConnected:true,capabilities:{boards:[before.boards[0]]},
  hass:{connection,user:{id:'admin',is_admin:true},devices:{},callWS:async request=>{seen.push(request.action);return {boards:before,note:null};}},
  settingsPanel:{dialog:{open:true},boards:{snapshot:before,busy:false,dirty:()=>false,
   syncNativeLabels:()=>seen.push('labels'),adopt:()=>assert.fail('The editor would be replaced'),
   q:()=>assert.fail('An unchanged draft must not become stale')}},updatePicker:()=>seen.push('picker')};
 const previous=workspace.hass;
 workspace.hass={...previous,devices:{device:alias}};
 await new NativeRoomRefresh(workspace).changed(previous,workspace.hass);
 assert.deepEqual(seen,['picker','labels','read_workspace']);
});

test('A held retired metadata connection never blocks or clears its replacement read owner',async()=>{
 const old=deferred(),next=deferred();let reads=0,applied=0;
 const workspace={isConnected:true,capabilities:{boards:[]},hass:{connection:{},user:{id:'admin',is_admin:true},callWS:()=>old.promise},settingsPanel:{boards:{updateMetadata:()=>applied++}}};
 const refresh=new NativeRoomRefresh(workspace),retired=refresh.refresh();refresh.disconnect();
 workspace.hass={...workspace.hass,connection:{},callWS:()=>{reads++;return next.promise;}};
 const replacement=refresh.refresh();
 try{
  assert.equal(reads,1);old.resolve({boards:settings(),note:null});await retired;assert.equal(refresh.task,replacement);assert.equal(applied,0);
  next.resolve({boards:settings(),note:null});await replacement;assert.equal(applied,1);
 }finally{old.resolve({boards:settings(),note:null});next.resolve({boards:settings(),note:null});await Promise.all([retired,replacement]);}
});
