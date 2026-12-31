import test from 'node:test';
import assert from 'node:assert/strict';
import {browserUser} from './library-session.mjs';
import {ConnectedScheduleWriter} from '../../custom_components/vestahome/frontend/connected-schedule-writer.js';
import {ScheduleClient} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

const id='11111111-1111-4111-8111-111111111111',operation='22222222-2222-4222-8222-222222222222';
function fixture(){
  const state={frames:[],lost:false,missing:false,changed:false},hass={connection:{},user:{...browserUser(),is_admin:true}},scope={page:{collection:id,store_id:id,generation:'1',entries:[{id,can_edit:true,can_cancel:true,redacted:false,state:'active'}],targets:[{id}]},connection:hass.connection,policy:{collection:id},epoch:1};
  const reader={scope,epoch:1,getHass:()=>hass,async check(){if(state.changed)throw new Error('Changed policy');},async policy(){return scope.policy;},async list(){return scope.page;},async exchange(frame){state.frames.push(structuredClone(frame));if(['schedule_change','schedule_rotation_change'].includes(frame.op)){if(state.lost)throw new Error('Lost response');return {};}assert.equal(frame.op,'schedule_original');return state.missing?null:{collection:id,operation_id:operation,outcome:'committed'};}};
  const writer=new ConnectedScheduleWriter(reader),change={op:'edit',store_id:id,generation:'1',request_id:operation,id,definition:{target_id:id,message:{canary:'frozen'},options:{},local:'2027-01-01T12:00',repeat:'once'}};
  return {writer,reader,state,change};
}

test('Connected Schedule retires stale reviews during policy admission and retains recovery after dispatch',async()=>{
  for(const mode of ['scope','review','sent']){
    const {writer,reader,state,change}=fixture(),policy=Promise.withResolvers();
    const client=new ScheduleClient(reader.getHass,new Set(['Blank']));
    client.connected=true;client.writer=writer;
    let active=true,valid=true;
    reader.check=()=>policy.promise;
    const exchange=reader.exchange;
    reader.exchange=request=>{active=valid=false;return exchange(request);};
    const writing=client.change(change,{current:()=>active,review:()=>{if(!valid)throw new Error('retired');}});
    if(mode==='scope')active=false;
    if(mode==='review')valid=false;
    policy.resolve();
    if(mode==='sent')await writing;
    else await assert.rejects(writing);
    assert.equal(writer.pending,null);
    assert.deepEqual(state.frames.map(frame=>frame.op),mode==='sent'?['schedule_change','schedule_original']:[]);
  }
});

test('Missed recurring snapshots reject edits and timing-only dispatch even with stale positive capabilities',async()=>{
  for(const op of ['edit','retime']){
    const {writer,reader,state,change}=fixture();
    Object.assign(reader.scope.page.entries[0],{state:'missed',series_id:operation,can_edit:op==='edit',can_retime:op==='retime'});
    await assert.rejects(writer.change({...change,op}));
    assert.equal(writer.pending,null);assert.deepEqual(state.frames,[]);
  }
});

test('Rotation schedules default to public, respect inherited privacy and retain private edits',async()=>{
  for(const [op,privateSource,expected] of [['create',false,false],['create',true,true],['edit',false,true]]){
    const {writer,reader,state,change}=fixture();
    if(op==='create')reader.scope.page.entries=[];
    else Object.assign(reader.scope.page.entries[0],{private:true,content_kind:'rotation'});
    change.definition.message={kind:'rotation'};
    await writer.change({...change,op,rotationPrivate:privateSource});
    assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_rotation_change','schedule_original']);
    assert.equal(state.frames[0].private,expected);
    assert.ok(!Object.hasOwn(state.frames[0].change,'rotationPrivate'));
  }
});
test('One schedule write uses captured scope, confirms receipt and sends no initialization',async()=>{
  const {writer,state,change}=fixture();await writer.change(change);assert.equal(writer.pending,null);
  assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_change','schedule_original']);assert.equal(state.frames[0].private,false);assert.equal(state.frames[0].confirmed,false);
});
for(const op of ['edit','retime','resume'])test('Virtual Rotation '+op+' requires positive availability through dispatch',async()=>{
  const {writer,reader,state,change}=fixture(),page=reader.scope.page,target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
  Object.assign(page.entries[0],{target_id,state:'paused',revision:1,
    can_retime:op==='retime',can_edit:op!=='retime',redacted:op==='retime'});
  if(op!=='retime')page.entries[0].content_kind='rotation';
  Object.assign(change,{op,revision:1});
  if(op==='resume')delete change.definition;
  else{
    change.definition.target_id=target_id;
    if(op==='retime')delete change.definition.message;
    else change.definition.message={kind:'rotation',definition:{product:'Note'}};
  }
  for(const grant of [undefined,false,true]){
    page.note_rotation_available=grant;
    let checks=0;
    reader.check=async()=>{checks++;page.note_rotation_available=false;};
    await assert.rejects(writer.change(change),{code:'invalid_schedule_response'});
    assert.equal(checks,grant?1:0);
    assert.deepEqual(state.frames,[]);
    assert.equal(writer.pending,null);
  }
});

test('First virtual Rotation creation has no existing row to grant edit availability',async()=>{
  const {writer,reader,state,change}=fixture();
  reader.scope.page.entries=[];
  reader.scope.page.note_rotation_available=false;
  change.op='create';
  Object.assign(change.definition,{target_id:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,message:{kind:'rotation',definition:{product:'Note'}}});
  await writer.change(change);
  assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_rotation_change','schedule_original']);
});

test('Verified virtual Note Rotation Resume uses the original schedule outside the Board picker',async()=>{
  const {writer,reader,state,change}=fixture(),page=reader.scope.page;
  Object.assign(page.entries[0],{target_id:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,content_kind:'rotation',state:'paused',revision:1});
  const {definition:_definition,...intent}=change,resume={...intent,op:'resume',revision:1};
  page.note_rotation_available=true;
  await writer.change(resume);
  assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_change','schedule_original']);
  assert.equal(state.frames[0].change.op,'resume');
  assert.equal(writer.pending,null);
});
test('A redacted virtual Note retime keeps the reviewed identity and never requires the Rotation content',async()=>{
  const {writer,reader,state,change}=fixture(),page=reader.scope.page;
  Object.assign(page.entries[0],{target_id:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,private:true,redacted:true,
    can_edit:false,can_retime:true,revision:1});
  const {local,repeat}=change.definition;
  const retime={...change,op:'retime',definition:{target_id:id,local,repeat}};
  page.note_rotation_available=true;
  await assert.rejects(writer.change(retime));
  retime.definition.target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
  reader.exchange=async frame=>{state.frames.push(frame);return {collection:id,operation_id:operation,outcome:'committed'};};
  await writer.change(retime);
  assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_retime','schedule_original']);
  assert.equal(state.frames[0].target_id,VIRTUAL_NOTE_PLAYBACK_TARGET_ID);
  assert.equal(Object.hasOwn(state.frames[0],'message'),false);
  assert.equal(writer.pending,null);
});
for(const product of ['Flagship','Note'])for(const op of ['edit','resume'])test(product+' virtual Rotation '+op+' recovers exactly once after restart',async()=>{
  const {writer,reader,state,change}=fixture(),page=reader.scope.page;
  const virtual=product==='Note'?VIRTUAL_NOTE_PLAYBACK_TARGET_ID:id;
  Object.assign(page.entries[0],{target_id:virtual,private:true,content_kind:'rotation',revision:1});
  Object.assign(change.definition,{target_id:virtual,message:{version:1,kind:'rotation',
    definition:product==='Note'?{product,version:2}:{version:1}}});
  if(product==='Note')page.note_rotation_available=true;
  if(op==='resume'){
    page.entries[0].state='paused';
    delete change.definition;Object.assign(change,{op,revision:1});
  }
  state.lost=true;
  await assert.rejects(writer.change(change));
  const restarted=new ConnectedScheduleWriter(reader);
  assert.equal(restarted.pending.operation,operation);
  await assert.rejects(restarted.change(change),{code:'schedule_action_pending'});
  await restarted.recover();
  assert.equal(restarted.pending,null);
  assert.deepEqual(state.frames.map(frame=>frame.op),[op==='resume'?'schedule_change':'schedule_rotation_change','schedule_original']);
  assert.equal(state.frames[0].private,op==='edit');
  if(op==='edit')assert.equal(state.frames[0].change.definition.target_id,virtual);
  else assert.deepEqual(state.frames[0].change,change);
  assert.equal(state.frames[1].operation,state.frames[0].change.request_id);
});
test('Lost response retains metadata only, blocks another dispatch and checks original without replay',async()=>{
  const {writer,state,change,reader}=fixture();state.lost=true;await assert.rejects(writer.change(change));
  assert.deepEqual(Object.keys(writer.pending).sort(),['collection','connected','operation','store_id']);assert.ok(!JSON.stringify(writer.pending).includes('canary'));
  await assert.rejects(writer.change(change),{code:'schedule_action_pending'});reader.scope=null;reader.epoch++;
  state.missing=true;await assert.rejects(writer.recover(),{code:'schedule_action_pending'});assert.ok(writer.pending);
  state.missing=false;await writer.recover();assert.equal(writer.pending,null);assert.equal(state.frames.filter(frame=>frame.op==='schedule_change').length,1);
});
test('Private peer cancellation never fetches content and still requires explicit confirmation',async()=>{
  const {writer,reader,state,change}=fixture();reader.scope.page.entries[0]={id,redacted:true,can_edit:false,can_cancel:true,state:'active'};
  await assert.rejects(writer.change(change));assert.equal(state.frames.length,0);
  await writer.change({...change,op:'delete',definition:undefined,confirm:true,confirmed:true});assert.equal(state.frames[0].confirmed,true);assert.equal(state.frames[0].change.confirm,true);
});
test('Changed policy, unbound targets, claimed rows and stale scopes deny before dispatch',async()=>{
  for(const mutate of [f=>f.state.changed=true,f=>f.change.definition.target_id=operation,f=>f.reader.scope.page.entries[0].state='claimed',f=>f.change.generation='2']){
    const f=fixture();mutate(f);await assert.rejects(f.writer.change(f.change));assert.equal(f.state.frames.length,0);assert.equal(f.writer.pending,null);
  }
});
test('Connected cancellation batches dispatch once, verify the original receipt and reject an ineligible target',async()=>{
  const {writer,reader,state,change}=fixture(),other='33333333-3333-4333-8333-333333333333';
  reader.scope.page.entries[0].revision=1;
  reader.scope.page.entries.push({id:other,revision:2,can_cancel:false,state:'active'});
  const batch={op:'delete_selected',store_id:change.store_id,generation:change.generation,request_id:operation,
    confirm:true,confirmed:true,entries:[{id,revision:1},{id:other,revision:2}]};
  await assert.rejects(writer.change(batch));assert.equal(state.frames.length,0);
  reader.scope.page.entries[1].can_cancel=true;
  reader.exchange=async frame=>{state.frames.push(frame);return {collection:id,operation_id:operation,outcome:'committed'};};
  await writer.change(batch);
  assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_change','schedule_original']);
  assert.deepEqual(state.frames[0].change.entries,batch.entries);assert.equal(writer.pending,null);
});
test('Only explicit review of an unchanged current list can acknowledge a missing receipt',async()=>{
  const {writer,state,change,reader}=fixture();state.lost=true;state.missing=true;await assert.rejects(writer.change(change));
  const reviewed={...reader.scope.page,policy_revision:'1'};reader.list=async()=>({...reviewed,generation:'2'});
  await assert.rejects(writer.recover(reviewed));assert.ok(writer.pending);
  reader.list=async()=>reviewed;await writer.recover(reviewed);assert.equal(writer.pending,null);
  assert.equal(state.frames.filter(frame=>frame.op==='schedule_change').length,1);
});
test('Schedule acknowledgment checks again for the receipt and cannot clear a moved review',async()=>{
  for(const committed of [false,true]){
    const {writer,state,change,reader}=fixture();state.lost=true;state.missing=!committed;
    await assert.rejects(writer.change(change));
    const reviewed=reader.scope.page;const exchange=reader.exchange;
    reader.exchange=async frame=>{const value=await exchange(frame);reader.scope.page={...reviewed,generation:'2'};return value;};
    if(committed)assert.equal((await writer.recover(reviewed)).generation,'2');
    else await assert.rejects(writer.recover(reviewed));
    assert.equal(writer.pending===null,committed);
    assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_change','schedule_original']);
  }
});
test('Post-dispatch authority or store refusals never clear the unresolved original',async()=>{
  for(const code of ['connected_unauthorized','stale_schedules','target_unavailable','quiet_hours']){
    const {writer,reader,change,state}=fixture();reader.exchange=async frame=>{state.frames.push(frame);throw Object.assign(new Error('Refused'),{code});};
    await assert.rejects(writer.change(change),{code});assert.ok(writer.pending);assert.equal(state.frames.length,1);
    await assert.rejects(writer.change(change),{code:'schedule_action_pending'});assert.equal(state.frames.length,1);
  }
});
test('Fresh activation requires a captured eligible scope and sends only one explicit initialization',async()=>{
  const {reader,writer,state}=fixture();
  await assert.rejects(writer.initialize());assert.equal(state.frames.length,0);
  reader.scope.page={collection:id,state:'uninitialized',store_id:null,generation:null,can_initialize:true,has_existing_data:false};
  reader.exchange=async frame=>{state.frames.push(frame);return {};};
  await writer.initialize();assert.deepEqual(state.frames,[{op:'schedule_initialize',collection:id,store_id:null,generation:null,confirmed:true}]);
  reader.scope.page.has_existing_data=true;await assert.rejects(writer.initialize());assert.equal(state.frames.length,1);
});

test('Schedule changes stay unsent if this tab cannot verify exclusive recovery storage',async()=>{
  const {writer,reader,state,change}=fixture(),key=writer.originals.key;
  const storage=sessionStorage,set=storage.setItem;
  try{
    storage.setItem=()=>{};
    await assert.rejects(writer.change(change),{code:'schedule_checkpoint_unavailable'});
    assert.equal(writer.pending,null);
  }finally{storage.setItem=set;}
  storage.setItem(key,'unreadable');
  await assert.rejects(writer.change(change),{code:'schedule_checkpoint_unavailable'});
  assert.equal(storage.getItem(key),'unreadable');
  storage.removeItem(key);
  reader.getHass().user.is_admin=false;
  await assert.rejects(writer.change(change));
  assert.equal(state.frames.length,0);
  reader.getHass().user.is_admin=true;
  await writer.change(change);
  assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_change','schedule_original']);
  assert.equal(storage.getItem(key),null);
});

test('A refreshed browser recovers the same administrator schedule original without a second write',async()=>{
  const {writer,state,change,reader}=fixture(),saved=new Map();
  const prior=Object.getOwnPropertyDescriptor(globalThis,'sessionStorage');
  Object.defineProperty(globalThis,'sessionStorage',{configurable:true,value:{
    getItem:key=>saved.get(key)??null,setItem:(key,value)=>saved.set(key,value),removeItem:key=>saved.delete(key),
  }});
  try{
    const hass=reader.getHass();
    hass.user={is_admin:true,id:'first'};
    state.lost=true;
    await assert.rejects(writer.change(change));
    hass.user={is_admin:true,id:'another'};
    assert.equal(new ConnectedScheduleWriter(reader).pending,null);
    hass.user={is_admin:true,id:'first'};
    const reloaded=new ConnectedScheduleWriter(reader);
    assert.equal(reloaded.pending.operation,operation);
    await reloaded.recover();
    assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_change','schedule_original']);
    assert.equal(saved.size,0);
  }finally{
    if(prior)Object.defineProperty(globalThis,'sessionStorage',prior);
    else delete globalThis.sessionStorage;
  }
});
