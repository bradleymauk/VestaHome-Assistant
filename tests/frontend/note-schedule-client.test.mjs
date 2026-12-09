import test from 'node:test';
import assert from 'node:assert/strict';
import {ScheduleClient} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {VIRTUAL_NOTE_SCHEDULE_STORE_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

const id='02453b09-2450-40c7-8af0-6db7e8c532a7';
const operation='5e527dfb-38a9-4dbd-8712-ef62e34b9d37';
const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
const row={id,target:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',local:'2026-12-31T09:00',repeat:'once',state:'paused',zone:'UTC'};

test('reviewed virtual Note actions use the connected Schedule carrier and recover without a resend',async()=>{
  const collection='a6bbe8a1-9b93-4015-b675-a9f7e82631d0',calls=[];
  const page={collection,revision:4,entries:[row],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,
    visible:true,time_zone:'UTC',policy_revision:'2'};
  const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async wire=>{
    if(wire.action==='status')return {connected:true};
    const request=JSON.parse(wire.payload);
    calls.push([wire.type,request]);
    if(request.op==='policy')return {payload:JSON.stringify({version:2,
      result:{collection,generation:'0',policy_revision:'2',role:null,group:null}})};
    if(request.op==='schedules')return {payload:JSON.stringify({version:2,result:page})};
    if(request.op==='schedule_get')return {payload:JSON.stringify({version:2,
      result:{...page,row_id:id,frame}})};
    if(request.op==='schedule_change')throw new Error('Reply lost after commit');
    return {payload:JSON.stringify({version:2,result:{...page,revision:5,entries:[],
      receipt:{request_id:operation,revision:5}}})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const reviewed=await client.list({note:true});
  assert.deepEqual((await client.request({op:'get',id},{page:reviewed,current:()=>true})).message,frame);
  await assert.rejects(client.change({op:'delete',id,confirm:true,store_id:reviewed.store_id,
    generation:reviewed.generation,request_id:operation},{page:reviewed,current:()=>true}));
  assert.equal((await client.reconcile({note:true,current:()=>true})).generation,5);
  assert.deepEqual(calls.map(([type,request])=>[type,request.op]),
    [['vestahome/library','policy'],['vestahome/library','schedules'],['vestahome/library','policy'],['vestahome/library','schedule_get'],
      ['vestahome/library','schedule_change'],['vestahome/library','schedule_original']]);
  assert.equal(calls[4][1].change.request_id,operation);
  assert.equal(calls[5][1].operation,operation);
});

test('Virtual Note Schedule retires a held list and rejects a lower generation for the same authority',async()=>{
  const envelope=revision=>({payload:JSON.stringify({revision,entries:[row],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true})});
  let release,first=true,revision=2;
  const started=Promise.withResolvers();
  const hass={connection:{},user:{id:'admin',is_admin:true},callWS(wire){
    if(wire.action==='status')return Promise.resolve({});
    if(first){first=false;return new Promise(resolve=>{release=resolve;started.resolve();});}
    return Promise.resolve(envelope(revision));
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const held=client.list({note:true});
  await started.promise;
  const displayed=await client.list({note:true});
  assert.equal(displayed.generation,2);
  assert.equal(await client.verifyScheduleDisplay(displayed,()=>true),true);
  release(envelope(1));
  await assert.rejects(held,{code:'connected_schedule_read_superseded'});
  revision=1;
  await assert.rejects(client.list({note:true}),{code:'connected_schedule_read_superseded'});
  hass.user={id:'another-admin',is_admin:true};
  assert.equal(await client.verifyScheduleDisplay(displayed,()=>true),false);
  assert.equal((await client.list({note:true})).generation,1);
  revision=0;
  client.disconnect();
  assert.equal((await client.list({note:true})).generation,0);
});

test('connected virtual Note Schedule retires displayed rows on policy loss and never falls back',async()=>{
  const collection='a6bbe8a1-9b93-4015-b675-a9f7e82631d0';
  let policy_revision='2',connected=true;
  const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async wire=>{
    assert.equal(wire.type,'vestahome/library');
    if(wire.action==='status')return {connected};
    const {op}=JSON.parse(wire.payload);
    const result=op==='policy'?{collection,generation:'1',policy_revision,role:null,group:null}
      :{collection,policy_revision,revision:4,entries:[row],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,
        visible:true,time_zone:'UTC'};
    return {payload:JSON.stringify({version:2,result})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const page=await client.list({note:true});
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),true);
  policy_revision='3';
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),false);
  connected=false;
  await assert.rejects(client.list({note:true}));
});

test('shared Schedule reads only reviewed Note frames and never retries an uncertain write',async()=>{
  const calls=[];
  const pageReply=(revision,entries)=>({revision,entries,target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true});
  let reply=pageReply(4,[row]),current=true,held;
  const envelope=value=>({payload:JSON.stringify(value)});
  const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async wire=>{
    if(wire.action==='status')return {};
    assert.equal(wire.type,'vestahome/schedules');
    const request=JSON.parse(wire.payload);
    calls.push(request);
    if(request.op==='get')return new Promise(resolve=>{held=result=>resolve(envelope(result));});
    return envelope(reply);
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const page=await client.list({note:true,current:()=>current});
  assert.equal(page.targets[0].id,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.equal(page.entries[0].state,'paused');
  const preview=client.request({op:'get',id},{page,current:()=>current});
  current=false;
  held({revision:4,row_id:id,target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,frame});
  await assert.rejects(preview);
  current=true;
  const mismatched=client.request({op:'get',id},{page,current:()=>current});
  held({revision:5,row_id:id,target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,frame});
  await assert.rejects(mismatched);
  reply={...pageReply(5,[]),receipt:{request_id:operation,revision:5}};
  const updated=await client.change({op:'delete',id,confirm:true,store_id:page.store_id,generation:page.generation,request_id:operation},{page,current:()=>current});
  assert.deepEqual(updated.entries,[]);
  assert.deepEqual(calls.at(-1),{product:'Note',op:'delete',store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,generation:'4',id,confirm:true,request_id:operation});
  reply=pageReply(4,[row]);
  await assert.rejects(client.list({note:true}),{code:'connected_schedule_read_superseded'});
  hass.callWS=async request=>{calls.push(JSON.parse(request.payload));throw new Error('lost reply');};
  await assert.rejects(client.change({op:'create',id,store_id:updated.store_id,generation:updated.generation,request_id:operation,definition:{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,local:row.local,repeat:row.repeat,message:frame}},{page:updated,current:()=>current}));
  await assert.rejects(client.change({op:'create',id,store_id:updated.store_id,generation:updated.generation,request_id:operation,definition:{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,local:row.local,repeat:row.repeat,message:frame}},{page:updated,current:()=>current}),{code:'schedule_action_pending'});
  assert.equal(calls.filter(call=>['create','delete'].includes(call.op)).length,2);
  hass.callWS=async wire=>{
    calls.push(JSON.parse(wire.payload));
    return envelope({...pageReply(7,[row]),receipt:{request_id:operation,revision:6}});
  };
  assert.equal((await client.reconcile({note:true,current:()=>current})).generation,7);
  assert.deepEqual(calls.at(-1),{product:'Note',op:'original',store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,operation});
  assert.equal(client.pendingNoteSchedule,null);
});

test('a reloaded checkpoint requires review of the latest page when the receipt is missing',async()=>{
  const requests=[];
  const memory=new Map(),previous=Object.getOwnPropertyDescriptor(globalThis,'sessionStorage');
  Object.defineProperty(globalThis,'sessionStorage',{configurable:true,value:{
    getItem:key=>memory.get(key)??null,
    setItem:(key,value)=>memory.set(key,value),
    removeItem:key=>memory.delete(key),
  }});
  try {
    let revision=4;
    const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async wire=>{
      if(wire.action==='status')return {};
      const request=JSON.parse(wire.payload);
      requests.push(request.op);
      if(request.op==='delete')throw new Error('lost reply');
      return {payload:JSON.stringify({revision,entries:[row],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,receipt:null})};
    }};
    const current=()=>true;
    const first=new ScheduleClient(()=>hass,new Set(['Blank']));
    const page=await first.list({note:true,current});
    await assert.rejects(first.change({op:'delete',id,confirm:true,store_id:page.store_id,generation:page.generation,request_id:operation},{page,current}));
    const reloaded=new ScheduleClient(()=>hass,new Set(['Blank']));
    const reviewed=await reloaded.reconcile({note:true,current});
    assert.equal(reviewed.originalMissing,operation);
    revision++;
    const newer=await reloaded.reconcile({note:true,current,reviewed});
    assert.equal(newer.generation,5);
    assert.ok(reloaded.pendingNoteSchedule);
    await reloaded.reconcile({note:true,current,reviewed:newer});
    assert.equal(reloaded.pendingNoteSchedule,null);
    assert.deepEqual(requests,['list','delete','original','original','original']);
    assert.equal(memory.size,0);
  } finally {
    if(previous)Object.defineProperty(globalThis,'sessionStorage',previous);
    else delete globalThis.sessionStorage;
  }
});
