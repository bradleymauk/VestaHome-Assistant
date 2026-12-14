import test from 'node:test';
import assert from 'node:assert/strict';
import {PlaygroundRoomClient,roomSetupSnapshot} from '../../custom_components/vestahome/frontend/playground-room-client.js';
import {NativeRoomRefresh} from '../../custom_components/vestahome/frontend/native-room-refresh.js';

const settings=(area=null)=>({version:2,revision:'0',baseline:'a'.repeat(64),preferred_entry_id:null,boards:[{entry_id:'virtual',name:'Playground',virtual:true,device_id:'device',area_id:area,polling:false,available:true,appearance:'Black'}],areas:[{area_id:'office',name:'Office'}],recovery:null});
const pending=()=>({version:1,required:true,entry_id:'virtual',review:'b'.repeat(64),settings:settings()});
const done=()=>({version:1,required:false,entry_id:null,review:null,settings:null});
const deferred=()=>{let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};};

test('Initial room setup requires an actual available virtual device and an exact bounded review',()=>{
 assert.ok(Object.isFrozen(roomSetupSnapshot(pending())));assert.equal(roomSetupSnapshot(done()).required,false);
 for(const change of [{required:'yes'},{review:'bad'},{entry_id:'missing'},{secret:'forbidden'}, {settings:{...settings(),boards:[{...settings().boards[0],virtual:false}]}}])assert.throws(()=>roomSetupSnapshot({...pending(),...change}));
 assert.throws(()=>roomSetupSnapshot({...done(),review:'b'.repeat(64)}));
});

test('Explicit No room is sent as null and completion is independent of assignment',async()=>{
 const calls=[],hass={connection:{},callWS:async command=>{calls.push(command);return command.action==='read'?pending():done();}},client=new PlaygroundRoomClient(()=>hass);
 await client.read();await client.assign(null);assert.equal(JSON.parse(calls[1].settings).area_id,null);assert.equal(client.current.required,false);
 await assert.rejects(client.assign('office'));assert.equal(calls.length,2);
});

test('An uncertain assignment cannot be repeated; a read checks server completion first',async()=>{
 let fail=false,reads=0,assigns=0;
 const hass={connection:{},callWS:async command=>{if(command.action==='read')return ++reads===1?pending():done();assigns++;if(fail)throw {code:'network_failure'};return done();}},client=new PlaygroundRoomClient(()=>hass);
 await client.read();fail=true;await assert.rejects(client.assign('office'));await assert.rejects(client.assign('office'));assert.equal(assigns,1);assert.equal(client.uncertain,true);
 await client.read();assert.equal(client.current.required,false);assert.equal(client.uncertain,false);
});

test('A retired or disconnected connection cannot adopt late room setup replies',async()=>{
 for(const retire of ['invalidate','replace','disconnect']){
  const held=deferred();let hass={connection:{},callWS:()=>held.promise};const client=new PlaygroundRoomClient(()=>hass),read=client.read();
  if(retire==='invalidate')client.invalidate();else if(retire==='replace')hass={connection:{}};else hass.connection.connected=false;
  held.resolve(pending());await assert.rejects(read);assert.equal(client.current,null);
 }
});

test('Invalid room choices are refused before transport and stale reviews are never invented',async()=>{
 let calls=0;const hass={connection:{},callWS:async()=>{calls++;return pending();}},client=new PlaygroundRoomClient(()=>hass);
 await assert.rejects(client.assign('office'));await client.read();await assert.rejects(client.assign('missing'));await assert.rejects(client.assign(''));assert.equal(calls,1);
});

test('Room/floor metadata refresh coalesces events and does not replace dirty Settings fields',async()=>{
 const held=deferred(),status={textContent:''};let reads=0,adopted=0,updated=0;
 const connection={},workspace={isConnected:true,capabilities:{boards:[{entry_id:'virtual'}]},hass:{connection,user:{id:'admin',is_admin:true},devices:{},areas:{},floors:{},callWS:async()=>{reads++;return reads===1?held.promise:settings('office');}},
  settingsPanel:{dialog:{open:true},boards:{snapshot:settings(),busy:false,dirty:()=>true,adopt:()=>adopted++,updateMetadata:()=>updated++,q:()=>status}},updatePicker(){}};
 const refresh=new NativeRoomRefresh(workspace),first=refresh.refresh();refresh.refresh();held.resolve(settings('office'));await first;
 assert.equal(reads,2);assert.equal(adopted,0);assert.equal(updated,2);assert.match(status.textContent,/Cancel edits and refresh/);
 const previous=workspace.hass;workspace.hass={...previous,floors:{renamed:{name:'Renamed floor'}}};await refresh.changed(previous,workspace.hass);assert.equal(reads,3);
});

test('Retired metadata reads cannot apply to a new workspace connection',async()=>{
 const held=deferred();let applied=0;const workspace={isConnected:true,capabilities:{boards:[]},hass:{connection:{},user:{id:'admin',is_admin:true},callWS:()=>held.promise},settingsPanel:{boards:{updateMetadata:()=>applied++}}};
 const refresh=new NativeRoomRefresh(workspace),read=refresh.refresh();refresh.disconnect();workspace.hass={connection:{}};held.resolve(settings());await read;assert.equal(applied,0);
});

test('A device alias updates labels and an unchanged settings reply leaves the editor mounted',async()=>{
 const connection={},alias={identifiers:[['vestahome','virtual']],name_by_user:'Renamed device'};
 const seen=[],before=settings('office');
 const workspace={isConnected:true,capabilities:{boards:[before.boards[0]]},
  hass:{connection,user:{id:'admin',is_admin:true},devices:{},callWS:async request=>{seen.push(request.action);return before;}},
  settingsPanel:{dialog:{open:true},boards:{snapshot:before,busy:false,dirty:()=>false,
   syncNativeLabels:()=>seen.push('labels'),adopt:()=>assert.fail('The editor would be replaced'),
   q:()=>assert.fail('An unchanged draft must not become stale')}},updatePicker:()=>seen.push('picker')};
 const previous=workspace.hass;
 workspace.hass={...previous,devices:{device:alias}};
 await new NativeRoomRefresh(workspace).changed(previous,workspace.hass);
 assert.deepEqual(seen,['picker','labels','read']);
});

test('A held retired metadata connection never blocks or clears its replacement read owner',async()=>{
 const old=deferred(),next=deferred();let reads=0,applied=0;
 const workspace={isConnected:true,capabilities:{boards:[]},hass:{connection:{},user:{id:'admin',is_admin:true},callWS:()=>old.promise},settingsPanel:{boards:{updateMetadata:()=>applied++}}};
 const refresh=new NativeRoomRefresh(workspace),retired=refresh.refresh();refresh.disconnect();
 workspace.hass={...workspace.hass,connection:{},callWS:()=>{reads++;return next.promise;}};
 const replacement=refresh.refresh();
 try{
  assert.equal(reads,1);old.resolve(settings());await retired;assert.equal(refresh.task,replacement);assert.equal(applied,0);
  next.resolve(settings());await replacement;assert.equal(applied,1);
 }finally{old.resolve(settings());next.resolve(settings());await Promise.all([retired,replacement]);}
});
