import test from 'node:test';
import assert from 'node:assert/strict';
import {ScheduleClient,ownScheduleCancel} from '../custom_components/vestahome/frontend/schedule-panel.js';
import {BoardSession} from '../custom_components/vestahome/frontend/session.js';
import {Draft} from '../custom_components/vestahome/frontend/editor.js';

const identity='00000000-0000-4000-8000-000000000001',requestId='00000000-0000-4000-8000-000000000002';
const message=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const response=outcome=>({payload:JSON.stringify({state:'ready',store_id:identity,generation:'2',operation_id:requestId,publication_outcome:outcome,entries:[],quiet:{enabled:false,periods:Array.from({length:7},()=>({enabled:true,start:'20:30',end:'07:00'}))}})});
const deferred=()=>{let resolve;return {promise:new Promise(yes=>resolve=yes),resolve};};

test('Escape unwinds only the innermost schedule editor or review, never its management dialog too',()=>{
  const closed=[],dialog=name=>({open:true,close(){this.open=false;closed.push(name);}}),main=dialog('main'),edit=dialog('edit'),confirm=dialog('confirm');let prevented=0;const event={preventDefault(){prevented++;},stopPropagation(){}};
  ownScheduleCancel(event,main,edit,confirm);assert.deepEqual(closed,['confirm']);assert.equal(main.open,true);ownScheduleCancel(event,main,edit,confirm);assert.deepEqual(closed,['confirm','edit']);assert.equal(main.open,true);ownScheduleCancel(event,main,edit,confirm);assert.deepEqual(closed,['confirm','edit','main']);assert.equal(prevented,3);
});

test('Schedule original request deeply owns its board snapshot and survives same-connection disconnect',async()=>{
  const wait=deferred(),listeners=new Map(),connection={addEventListener:(key,fn)=>listeners.set(key,fn),removeEventListener:key=>listeners.delete(key)};
  const client=new ScheduleClient(()=>({connection,callWS:()=>wait.promise}),new Set(['Blank']));
  const payload={op:'create',store_id:identity,generation:'1',request_id:requestId,id:identity,definition:{target_id:'synthetic',local:'2027-01-01T12:00',repeat:'once',message:message(),options:{}}};
  const action=client.change(payload);payload.definition.message.bits[0][0]='A';listeners.get('disconnected')();wait.resolve(response('committed'));await assert.rejects(action);
  assert.equal(client.pending.definition.message.bits[0][0],'Blank');assert.ok(Object.isFrozen(client.pending.definition.message.bits[0]));assert.equal(listeners.size,0);
});
test('Pending manual reservation is not success and checking it uses the same request until the original outcome is known',async()=>{
  let outcome='pending';const calls=[],hass={connection:{},callWS:async command=>{calls.push(JSON.parse(command.payload));return response(outcome);}};
  const client=new ScheduleClient(()=>hass,new Set(['Blank'])),payload={op:'publish_now',request_id:requestId,store_id:identity,generation:'1',id:identity,revision:1,confirm:true,override_quiet:false};
  await assert.rejects(client.change(payload),{code:'schedule_action_pending'});assert.ok(client.pending);outcome='blocked';assert.equal((await client.change(client.pending)).publication_outcome,'blocked');assert.deepEqual(calls,[payload,payload]);assert.equal(client.pending,null);
});
test('Quiet-hours refusal never silently retries and a subsequent explicit request carries only its one-send approval',async()=>{
  const calls=[],callbacks=[],connection={connected:true,addEventListener(){},removeEventListener(){},subscribeMessage:async callback=>{callbacks.push(callback);return()=>{};}};
  const hass={connection,callWS:async command=>{calls.push(command);if(calls.length===1)throw Object.assign(new Error('synthetic refusal'),{code:'quiet_hours'});return {publish_status:'acknowledged'};}};
  const session=new BoardSession(()=>{});await session.connect(hass,'synthetic',new Set(['Blank','A']));callbacks[0]({sequence:1,state:{current:message(),read_success:true,stale:false,publish_status:'idle',readback_status:'idle'}});
  const draft=new Draft({A:'A'});await session.send(draft);assert.equal(calls.length,1);assert.equal(session.quietBlocked,true);assert.match(session.notice,/blocked/);
  await session.send(draft,undefined,{quiet_override:true});assert.equal(calls.length,2);assert.equal(calls[1].quiet_override,true);assert.equal(session.quietBlocked,false);session.disconnect();
});
