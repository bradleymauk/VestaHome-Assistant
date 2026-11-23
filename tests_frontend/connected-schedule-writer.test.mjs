import test from 'node:test';
import assert from 'node:assert/strict';
import {ConnectedScheduleWriter} from '../custom_components/vestahome/frontend/connected-schedule-writer.js';

const id='11111111-1111-4111-8111-111111111111',operation='22222222-2222-4222-8222-222222222222';
function fixture(){
  const state={frames:[],lost:false,missing:false,changed:false},hass={connection:{}},scope={page:{collection:id,store_id:id,generation:'1',entries:[{id,can_edit:true,can_cancel:true,redacted:false,state:'active'}],targets:[{id}]},connection:hass.connection,policy:{collection:id},epoch:1};
  const reader={scope,epoch:1,getHass:()=>hass,async check(){if(state.changed)throw new Error('Changed policy');},async policy(){return scope.policy;},async list(){return scope.page;},async exchange(frame){state.frames.push(structuredClone(frame));if(frame.op==='schedule_change'){if(state.lost)throw new Error('Lost response');return {};}assert.equal(frame.op,'schedule_original');return state.missing?null:{collection:id,operation_id:operation,outcome:'committed'};}};
  const writer=new ConnectedScheduleWriter(reader),change={op:'edit',store_id:id,generation:'1',request_id:operation,id,definition:{target_id:id,message:{canary:'frozen'},options:{},local:'2027-01-01T12:00',repeat:'once'}};
  return {writer,reader,state,change};
}

test('One schedule write uses captured scope, confirms receipt and sends no initialization',async()=>{
  const {writer,state,change}=fixture();await writer.change(change);assert.equal(writer.pending,null);
  assert.deepEqual(state.frames.map(frame=>frame.op),['schedule_change','schedule_original']);assert.equal(state.frames[0].private,false);assert.equal(state.frames[0].confirmed,false);
});
test('Lost response retains metadata only, blocks another dispatch and checks original without replay',async()=>{
  const {writer,state,change,reader}=fixture();state.lost=true;await assert.rejects(writer.change(change));
  assert.deepEqual(Object.keys(writer.pending).sort(),['collection','connected','operation','store_id']);assert.ok(!JSON.stringify(writer.pending).includes('canary'));
  await assert.rejects(writer.change(change),{code:'schedule_action_pending'});reader.scope=null;reader.epoch++;
  state.missing=true;await assert.rejects(writer.reconcile(),{code:'schedule_action_pending'});assert.ok(writer.pending);
  state.missing=false;await writer.reconcile();assert.equal(writer.pending,null);assert.equal(state.frames.filter(frame=>frame.op==='schedule_change').length,1);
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
  const {writer,state,change,reader}=fixture();state.lost=true;await assert.rejects(writer.change(change));
  const reviewed={...reader.scope.page,policy_revision:'1'};reader.list=async()=>({...reviewed,generation:'2'});
  await assert.rejects(writer.acknowledge(reviewed));assert.ok(writer.pending);
  reader.list=async()=>reviewed;await writer.acknowledge(reviewed);assert.equal(writer.pending,null);
  assert.equal(state.frames.filter(frame=>frame.op==='schedule_change').length,1);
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
