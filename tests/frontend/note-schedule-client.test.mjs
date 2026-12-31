import test from 'node:test';
import assert from 'node:assert/strict';
import {browserUser} from './library-session.mjs';
import {ScheduleClient} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {VIRTUAL_NOTE_SCHEDULE_STORE_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

const id='02453b09-2450-40c7-8af0-6db7e8c532a7';
const operation='5e527dfb-38a9-4dbd-8712-ef62e34b9d37';
const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
const row={id,target:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',local:'2026-12-31T09:00',repeat:'once',state:'paused',zone:'UTC'};

test('reviewed virtual Note actions use the connected Schedule carrier and recover without a resend',async()=>{
  const collection='a6bbe8a1-9b93-4015-b675-a9f7e82631d0',calls=[];
  const store=VIRTUAL_NOTE_SCHEDULE_STORE_ID;
  const entry={id,series_id:id,target_id:store,revision:4,local:row.local,repeat:row.repeat,state:row.state,zone:row.zone,
    reason:'',private:false,redacted:false,own_group:true,can_edit:true,can_cancel:true,quiet_conflict:false,quiet_approved:false,
    author:'Alex',author_accent:'#ffaa11',creator_computer:'paired-a',
    last_saver:{name:'Casey',accent:'#11aaff',saved_utc:'2026-12-01T12:00:00Z'},frame_fingerprint:'a'.repeat(64)};
  const page={collection,generation:'4',entries:[entry],state:'ready',store_id:store,executor:store,
    targets:[{id:store,name:'Playground Assistant Note',special_bit:'Heart',product:'Note'}],time_zone:'UTC',policy_revision:'2'};
  let settled=false;
  const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async wire=>{
    if(wire.action==='status')return {connected:true};
    const request=JSON.parse(wire.payload);
    calls.push([wire.type,request]);
    if(request.op==='policy')return {payload:JSON.stringify({version:2,
      result:{collection,generation:'0',policy_revision:'2',role:null,group:null}})};
    if(request.op==='schedules')return {payload:JSON.stringify({version:2,result:settled?{...page,generation:'5',entries:[]}:page})};
    if(request.op==='schedule_get')return {payload:JSON.stringify({version:2,
      result:{collection,generation:page.generation,entry:{...entry,message:{version:1,kind:'board',product:'Note',frame},options:{}}}})};
    if(request.op==='schedule_change'){settled=true;throw new Error('Reply lost after commit');}
    return {payload:JSON.stringify({version:2,result:{collection,store_id:store,generation:'5',policy_revision:'2',
      operation_id:operation,outcome:'committed',committed_generation:'5'}})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const reviewed=await client.list({journal:'virtual-board'});
  const detail=await client.request({op:'get',id},{page:reviewed,current:()=>true});
  assert.deepEqual(detail.message,frame);
  assert.equal(reviewed.entries[0].author,'Alex');
  assert.equal(reviewed.entries[0].author_accent,'#ffaa11');
  assert.deepEqual(reviewed.entries[0].last_saver,entry.last_saver);
  await assert.rejects(client.change({op:'delete',id,confirm:true,store_id:reviewed.store_id,
    generation:reviewed.generation,request_id:operation},{page:reviewed,current:()=>true}));
  assert.equal((await client.reconcile({journal:'virtual-board',current:()=>true})).generation,5);
  assert.deepEqual(calls.map(([type,request])=>[type,request.op]),
    [['vestahome/library','policy'],['vestahome/library','schedules'],['vestahome/library','policy'],['vestahome/library','schedule_get'],
      ['vestahome/library','schedule_change'],['vestahome/library','schedule_original'],
      ['vestahome/library','policy'],['vestahome/library','schedules'],['vestahome/library','policy']]);
  assert.equal(calls[4][1].change.request_id,operation);
  assert.equal(calls[5][1].operation,operation);
});

test('Virtual Note Publish Now recovers the exact operation after restart without replay',async()=>{
  const calls=[];
  let published=false;
  const hass={connection:{},user:{id:'manual-admin',is_admin:true},callWS:async wire=>{
    if(wire.action==='status')return {connected:false,shared_execution:false};
    const request=JSON.parse(wire.payload);
    calls.push(request.op);
    if(request.op==='list')return {payload:JSON.stringify({
      revision:published?5:4,entries:published?[]:[{...row,state:'active'}],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true})};
    if(request.op==='publish_now'){published=true;throw Error('Lost reply');}
    assert.deepEqual(request,{product:'Note',op:'original',store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,operation});
    return {payload:JSON.stringify({revision:5,receipt:{request_id:operation,revision:5}})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const page=await client.list({journal:'virtual-board'});
  const change={op:'publish_now',id,confirm:true,store_id:page.store_id,generation:4,revision:4,override_quiet:false,request_id:operation};
  await assert.rejects(client.change(change,{page:{...page,targets:[]}}));
  await assert.rejects(client.change(change,{page}));
  const reloaded=new ScheduleClient(()=>hass,new Set(['Blank']));
  assert.deepEqual((await reloaded.reconcile({journal:'virtual-board'})).entries,[]);
  assert.equal(reloaded.pendingNoteSchedule,null);
  assert.deepEqual(calls,['list','publish_now','original','list']);
});

test('Provisioning leaves a native Note receipt readable but refreshes only through shared policy',async()=>{
  const store=VIRTUAL_NOTE_SCHEDULE_STORE_ID,collection=crypto.randomUUID(),calls=[];
  const shared=result=>({payload:JSON.stringify({version:2,result})});
  let provisioned=false;
  const hass={connection:{},user:{id:'provisioned-admin',is_admin:true},callWS:async wire=>{
    if(wire.action==='status')return {connected:provisioned,shared_execution:provisioned};
    const request=JSON.parse(wire.payload);
    calls.push([wire.type,request]);
    if(request.op==='list'&&!provisioned)return {payload:JSON.stringify({
      revision:4,entries:[row],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true})};
    if(request.op==='delete'){provisioned=true;throw Error('Lost reply');}
    if(request.op==='original')return {payload:JSON.stringify({revision:5,receipt:{request_id:operation,revision:5}})};
    if(request.op==='policy')return shared({collection,generation:'0',policy_revision:'2',role:null,group:null});
    assert.equal(request.op,'schedules');
    return shared({collection,generation:'5',entries:[],state:'ready',store_id:store,executor:store,
      targets:[],time_zone:'UTC',policy_revision:'2'});
  }};
  const first=new ScheduleClient(()=>hass,new Set(['Blank']));
  const page=await first.list({journal:'virtual-board'});
  await assert.rejects(first.change({op:'delete',id,confirm:true,store_id:page.store_id,
    generation:page.generation,request_id:operation},{page}));
  const reloaded=new ScheduleClient(()=>hass,new Set(['Blank']));
  await reloaded.list({journal:'virtual-board'});
  assert.equal((await reloaded.reconcile({journal:'virtual-board'})).collection,collection);
  assert.equal(reloaded.pendingNoteSchedule,null);
  assert.deepEqual(calls.filter(([type])=>type==='vestahome/schedules').map(([,request])=>request.op),
    ['list','delete','original']);
  assert.deepEqual(calls.at(-4),['vestahome/schedules',{product:'Note',op:'original',store_id:store,operation}]);
  assert.deepEqual(calls.slice(-3).map(([,request])=>request.op),['policy','schedules','policy']);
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
  const held=client.list({journal:'virtual-board'});
  await started.promise;
  const displayed=await client.list({journal:'virtual-board'});
  assert.equal(displayed.generation,2);
  assert.equal(await client.verifyScheduleDisplay(displayed,()=>true),true);
  release(envelope(1));
  await assert.rejects(held,{code:'connected_schedule_read_superseded'});
  revision=1;
  await assert.rejects(client.list({journal:'virtual-board'}),{code:'connected_schedule_read_superseded'});
  hass.user={id:'another-admin',is_admin:true};
  assert.equal(await client.verifyScheduleDisplay(displayed,()=>true),false);
  assert.equal((await client.list({journal:'virtual-board'})).generation,1);
  revision=0;
  client.disconnect();
  assert.equal((await client.list({journal:'virtual-board'})).generation,0);
});

test('connected virtual Note Schedule rejects a list when the closing Library generation changes',async()=>{
  const collection='a6bbe8a1-9b93-4015-b675-a9f7e82631d0';
  let generation='1',hold=false;
  const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async wire=>{
    if(wire.action==='status')return {connected:true};
    const request=JSON.parse(wire.payload);
    const policy={collection,generation,policy_revision:'2',role:null,group:null};
    if(request.op==='policy')return {payload:JSON.stringify({version:2,result:policy})};
    assert.equal(request.op,'schedules');
    assert.equal(request.product,'Note');
    if(hold)generation='2';
    return {payload:JSON.stringify({version:2,result:{collection,revision:4,entries:[row],
      target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,time_zone:'UTC',policy_revision:'2'}})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const reviewed=await client.list({journal:'virtual-board'});
  hold=true;
  await assert.rejects(client.list({journal:'virtual-board'}),{code:'schedule_projection_stale'});
  assert.equal(await client.verifyScheduleDisplay(reviewed,()=>true),true);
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
  const page=await client.list({journal:'virtual-board'});
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),true);
  policy_revision='3';
  assert.equal(await client.verifyScheduleDisplay(page,()=>true),false);
  connected=false;
  await assert.rejects(client.list({journal:'virtual-board'}));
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
  const page=await client.list({journal:'virtual-board',current:()=>current});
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
  await assert.rejects(client.list({journal:'virtual-board'}),{code:'connected_schedule_read_superseded'});
  hass.callWS=async request=>{calls.push(JSON.parse(request.payload));throw new Error('lost reply');};
  await assert.rejects(client.change({op:'create',id,store_id:updated.store_id,generation:updated.generation,request_id:operation,definition:{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,local:row.local,repeat:row.repeat,message:frame}},{page:updated,current:()=>current}));
  await assert.rejects(client.change({op:'create',id,store_id:updated.store_id,generation:updated.generation,request_id:operation,definition:{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,local:row.local,repeat:row.repeat,message:frame}},{page:updated,current:()=>current}),{code:'schedule_action_pending'});
  assert.equal(calls.filter(call=>['create','delete'].includes(call.op)).length,2);
  hass.callWS=async wire=>{
    const request=JSON.parse(wire.payload);
    calls.push(request);
    return envelope(request.op==='original'
      ?{revision:7,receipt:{request_id:operation,revision:6}}
      :pageReply(7,[row]));
  };
  assert.equal((await client.reconcile({journal:'virtual-board',current:()=>current})).generation,7);
  assert.deepEqual(calls.at(-2),{product:'Note',op:'original',store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,operation});
  assert.deepEqual(calls.at(-1),{product:'Note',op:'list'});
  assert.equal(client.pendingNoteSchedule,null);
});

test('Schedule denies ineligible rows and entire stale selections before retaining an original',async()=>{
  for(const [note,collection] of [[false],[true],[true,crypto.randomUUID()]]){
    let sends=0;
    const hass={user:{id:crypto.randomUUID(),is_admin:true},connection:{},callWS:async()=>{sends++;throw new Error('unexpected dispatch');}};
    const client=new ScheduleClient(()=>hass,new Set(['Blank']));
    const target_id=note?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:crypto.randomUUID();
    const first={id,state:'paused',target_id,revision:4,can_edit:true,can_cancel:true};
    const second={...first,id:crypto.randomUUID()};
    const page={state:'ready',note,collection,generation:note?4:'4',store_id:target_id,targets:[{id:target_id}]};
    const denied=async(patch,change,extra={})=>{
      const payload={store_id:page.store_id,generation:page.generation,request_id:operation,...change};
      await assert.rejects(client.change(payload,{page:{...page,entries:[{...first,...patch},second],...extra}}),
        {code:'invalid_schedule_response'});
      assert.equal(sends,0);
      assert.equal(client.pending,null);
      assert.equal(client.pendingNoteSchedule,null);
    };
    for(const patch of [{state:'claimed'},{can_cancel:false},...(collection?[{can_cancel:undefined}]:[])])
      await denied(patch,{op:'delete',id,confirm:true});
    const resume={op:'resume',id,revision:4};
    for(const patch of [{state:'active'},{can_edit:false},{redacted:true},{revision:5}])
      await denied(patch,resume);
    if(note)await denied({},resume,{targets:[]});
    const entries=[second,first].map(({id,revision})=>({id,revision}));
    const batch={op:'delete_selected',confirm:true,confirmed:true,entries};
    await denied({can_cancel:false},batch);
    await denied({revision:5},batch);
    await denied({},{...batch,entries:[entries[0],entries[0]]});
  }
});

test('Lost virtual Note Resume retains the exact original until the replacement page can be admitted',async()=>{
  const commands=[];
  let revision=4;
  const hass={user:{id:crypto.randomUUID(),is_admin:true},connection:{},callWS:async wire=>{
    if(wire.action==='status')return {connected:false};
    const command=JSON.parse(wire.payload);
    commands.push(command);
    if(command.op==='resume')throw Error('lost after commit');
    const reply=command.op==='original'?{revision:5,receipt:{request_id:operation,revision:5}}
      :{revision,entries:[revision===4?row:{...row,state:'active'}],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true};
    return {payload:JSON.stringify(reply)};
  }};
  const first=new ScheduleClient(()=>hass,new Set(['Blank']));
  const page=await first.list({journal:'virtual-board'});
  const resume={op:'resume',id,revision:4,store_id:page.store_id,generation:4,request_id:operation};
  await assert.rejects(first.change(resume,{page}),/lost after commit/);
  const restarted=new ScheduleClient(()=>hass,new Set(['Blank']));
  revision=6;
  await restarted.list({journal:'virtual-board'});
  revision=5;
  await assert.rejects(restarted.reconcile({journal:'virtual-board'}),{code:'connected_schedule_read_superseded'});
  assert.equal(restarted.pendingNoteSchedule?.request_id,operation);
  await assert.rejects(restarted.change(resume,{page}),{code:'schedule_action_pending'});
  revision=6;
  assert.equal((await restarted.reconcile({journal:'virtual-board'})).entries[0].state,'active');
  assert.equal(restarted.pendingNoteSchedule,null);
  assert.deepEqual(commands.map(command=>command.op),['list','resume','list','original','list','original','list']);
  for(const command of commands.filter(command=>command.op==='original'))
    assert.equal(command.operation,operation);
});

test('Note cancellation remains unsent if the tab cannot retain its original',async()=>{
  const hass={user:{...browserUser(),is_admin:true},connection:{},callWS:async()=>assert.fail('unsent')};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const page={note:true,generation:4,store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,entries:[{id,state:'paused',revision:4}]};
  const set=sessionStorage.setItem;
  try{
    sessionStorage.setItem=()=>{throw new Error('synthetic storage denial');};
    await assert.rejects(client.change({op:'delete',id,confirm:true,store_id:page.store_id,
      generation:4,request_id:operation},{page}),{code:'schedule_checkpoint_unavailable'});
    assert.equal(client.pendingNoteSchedule,null);
  }finally{sessionStorage.setItem=set;}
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
      if(request.op==='original')return {payload:JSON.stringify({revision,receipt:null})};
      return {payload:JSON.stringify({revision,entries:[row],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,receipt:null})};
    }};
    const current=()=>true;
    const first=new ScheduleClient(()=>hass,new Set(['Blank']));
    const page=await first.list({journal:'virtual-board',current});
    await assert.rejects(first.change({op:'delete',id,confirm:true,store_id:page.store_id,generation:page.generation,request_id:operation},{page,current}));
    const reloaded=new ScheduleClient(()=>hass,new Set(['Blank']));
    const reviewed=await reloaded.reconcile({journal:'virtual-board',current});
    assert.equal(reviewed.originalMissing,operation);
    revision++;
    const newer=await reloaded.reconcile({journal:'virtual-board',current,reviewed});
    assert.equal(newer.generation,5);
    assert.ok(reloaded.pendingNoteSchedule);
    await reloaded.reconcile({journal:'virtual-board',current,reviewed:newer});
    assert.equal(reloaded.pendingNoteSchedule,null);
    assert.deepEqual(requests,['list','delete','original','list','original','list','original','list']);
    assert.equal(memory.size,0);
  } finally {
    if(previous)Object.defineProperty(globalThis,'sessionStorage',previous);
    else delete globalThis.sessionStorage;
  }
});

test('virtual Note edit retains its original when the returned row does not match the edit',async()=>{
  const calls=[],local='2026-12-31T10:00';
  const page=(revision,entry)=>({revision,entries:[entry],target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true});
  const receipt={request_id:operation,revision:5};
  let edited=false;
  const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async wire=>{
    if(wire.action==='status')return {};
    const {op}=JSON.parse(wire.payload);
    calls.push(op);
    if(op==='edit')edited=true;
    const result=op==='list'?(edited?page(5,{...row,local}):page(4,row))
      :op==='original'?{revision:5,receipt}:{...page(5,row),receipt};
    return {payload:JSON.stringify(result)};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const reviewed=await client.list({journal:'virtual-board'});
  await assert.rejects(client.change({op:'edit',id,store_id:reviewed.store_id,generation:reviewed.generation,
    request_id:operation,definition:{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,local,repeat:row.repeat,message:frame}},
    {page:reviewed}),{code:'schedule_action_pending'});
  assert.equal(client.pendingNoteSchedule.request_id,operation);
  assert.equal((await client.reconcile({journal:'virtual-board',current:()=>true})).entries[0].local,local);
  assert.equal(client.pendingNoteSchedule,null);
  assert.deepEqual(calls,['list','edit','original','list']);
});
