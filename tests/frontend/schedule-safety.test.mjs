import test from 'node:test';
import './library-session.mjs';
import assert from 'node:assert/strict';
import {ScheduleClient,SchedulePanel,defaultScheduleLocal} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {BoardSession,publishBoardDraft} from '../../custom_components/vestahome/frontend/session.js';
import {Draft} from '../../custom_components/vestahome/frontend/editor.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {CAPTURED_BOARD_SOURCE_ID} from '../../custom_components/vestahome/frontend/rotation-blank-source.js';

function selectInline(workspace,entry=workspace.entryId){
  const target=entry===VIRTUAL_NOTE_WORKSPACE_TARGET_ID?{entry_id:entry,product:'Note',virtual:true}
    :workspace.capabilities.boards.find(board=>board.entry_id===entry);
  workspace.entryId=entry;
  workspace.selectedBoard={target,bound:target,readiness:{schedule:true},activeAdapter:target?.virtual?workspace.notePlayground:null};
}

const identity='00000000-0000-4000-8000-000000000001',requestId='00000000-0000-4000-8000-000000000002';
const message=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const response=outcome=>({payload:JSON.stringify({state:'ready',store_id:identity,generation:'2',operation_id:requestId,publication_outcome:outcome,entries:[],quiet:{enabled:false,periods:Array.from({length:7},()=>({enabled:true,start:'20:30',end:'07:00'}))}})});
const deferred=()=>{let resolve;return {promise:new Promise(yes=>resolve=yes),resolve};};

for(const journal of ['installation','virtual-board'])test(journal+' shares the native request lease and rejects an in-place actor change',async()=>{
  const held=deferred(),started=deferred(),requests=[];
  const hass={connection:{},user:{id:'original',is_admin:true},callWS:async wire=>{
    if(wire.action==='status')return {connected:false};
    requests.push(JSON.parse(wire.payload));started.resolve();return held.promise;
  }};
  const client=new ScheduleClient(()=>hass,new Set());
  const pending=client.list({journal});await started.promise;
  assert.equal(client.busy,true);
  await assert.rejects(client.request({op:'list'}),error=>error.code==='schedules_unavailable');
  assert.equal(requests.length,1);
  hass.user.id='replacement';
  held.resolve(journal==='installation'?response('published'):{payload:JSON.stringify({
    target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,entries:[]})});
  await assert.rejects(pending);
  assert.equal(client.admittedPages.size,0);assert.equal(client.busy,false);
});

test('A reviewed installation page cannot switch between native and shared writers or readers',async()=>{
  for(const connected of [true,false]){
    const sent=[],hass={connection:{},user:{id:'scope-change',is_admin:true},callWS:wire=>sent.push(wire)};
    const client=new ScheduleClient(()=>hass,new Set());
    client.connected=connected;
    client.writer.change=client.reader.get=value=>sent.push(value);
    const page={connected:!connected,state:'ready',store_id:identity,generation:'1',entries:[]};
    await assert.rejects(client.request({op:'get',id:requestId},{page}),{code:'invalid_schedule_response'});
    await assert.rejects(client.change({op:'create',request_id:requestId,store_id:identity,generation:'1'},{page}),{code:'invalid_schedule_response'});
    assert.deepEqual(sent,[]);
    assert.equal(client.pending,null);
  }
});

test('Schedule confirmation cannot acknowledge a replacement original at the same generation',()=>{
  const connection={},page={connected:true,generation:'1'},original={operation:requestId};
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{
    workspace:{_hass:{connection}},page,epoch:0,
    action:{op:'acknowledge_original',scope:page,epoch:0,connection,recovery:{journal:'installation',original}},
    confirm:{querySelector:()=>({checked:false}),close(){}},
    client:{pending:{...original}},
    run:()=>assert.fail('The reviewed original was replaced'),
  });
  panel.confirmChoice();
  assert.equal(panel.action,null);
});

for(const product of ['Note','Flagship'])for(const rotation of [false,true])test(`Direct physical ${product} ${rotation?'Rotation':'Board'} Schedule recovers lost create and edit replies by reading each receipt once`,async()=>{
  const native='direct-board',calls=[];
  const {payload}=response('published');
  const page=JSON.parse(payload);
  let captured;
  const workspace={isConnected:true,draft:new Draft({A:'A'},product),error:{},update(){},
    readTransition:()=>({strategy:'column'}),_hass:{connection:{connected:true},user:{id:'owner',is_admin:true},
      async callWS(command){
        if(command.type==='vestahome/library')return {connected:false};
        const data=JSON.parse(command.payload);
        calls.push(data.op);
        if(['create','edit'].includes(data.op)){captured=data;throw new Error('reply lost');}
        if(data.op==='original')assert.equal(data.request.request_id,captured.request_id);
        if(data.op==='get')return {payload:JSON.stringify({...page,entry:{id:captured.id,...captured.definition}})};
        return {payload:JSON.stringify({...page,operation_id:captured?.request_id,original_outcome:'committed'})};
      }}};
  workspace.capabilities={boards:[{entry_id:native,product,publication_mode:'direct'}]};
  selectInline(workspace,native);
  const client=new ScheduleClient(()=>workspace._hass,new Set(['Blank','A']));
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,client,scheduledMode:true,
    epoch:0,dialog:{open:false},inlineFields:{local:{value:'2027-01-01T12:00',reportValidity:()=>true},repeat:{value:'weekly'}}});
  if(rotation){
    const entries=[identity,requestId].map((id,index)=>({id,board:CAPTURED_BOARD_SOURCE_ID,
      message:workspace.draft.message(),transition:{strategy:index?'reverse-column':'column'}}));
    const definition={target_id:native,message:{version:1,kind:'rotation',
      definition:{...(product==='Note'?{version:2,product}:{version:1}),frequency_minutes:5,duration_minutes:20,entries}},
      options:{},local:'2027-01-01T12:00',repeat:'weekly'};
    await assert.rejects(panel.createCapturedInline(definition,()=>{}));
    assert.equal(captured.definition.message.definition.entries[1].transition.strategy,'reverse-column');
  }else await panel.createInline();
  assert.equal(captured.definition.target_id,native);
  if(!rotation&&product==='Note'){
    assert.equal(captured.definition.message.product,'Note');
    assert.equal(captured.definition.message.frame.columns,15);
    assert.equal(captured.definition.options.strategy,'column');
  }
  await client.reconcile();
  assert.equal(client.pending,null);
  const entry=await client.request({op:'get',store_id:identity,generation:page.generation,id:captured.id});
  assert.deepEqual(entry.message,captured.definition.message);
  const edit={...captured,op:'edit',request_id:requestId,definition:{...captured.definition,repeat:'daily'}};
  await assert.rejects(client.change(edit,{page:{...page,entries:[{id:edit.id,state:'active'}]}}));
  client.disconnect();
  const restarted=new ScheduleClient(()=>workspace._hass,new Set(['Blank','A']));
  assert.equal(restarted.pending.request_id,requestId);
  await restarted.reconcile();
  assert.equal(restarted.pending,null);
  assert.equal((await restarted.request({op:'get',store_id:identity,generation:page.generation,id:edit.id})).repeat,'daily');
  assert.deepEqual(calls,['list','create','original','list','get','edit','original','list','get']);
});

test('Scheduled Delete uses one existing cancellation review for single and selected rows, including action-button focus',()=>{
  for(const mode of ['single','bulk','action-focus','repeat','claimed','denied','pending','editor']){
    const calls=[],entry={id:identity,state:mode==='claimed'?'claimed':'missed',can_cancel:mode!=='denied'},row={},target=mode==='action-focus'?{closest:selector=>selector==='.schedule-row'?row:null}:row;
    const panel=Object.assign(Object.create(SchedulePanel.prototype),{page:{connected:true},client:{pending:mode==='pending'?{}:null},cancelSelection:new Set(mode==='bulk'?[identity,requestId]:[]),cancelEntries:()=>assert.fail('Delete wrote without review'),ask:(kind,row)=>calls.push([kind,row])});
    if(mode==='editor')target.matches=()=>true;
    panel.key({key:'Delete',target,currentTarget:row,repeat:mode==='repeat',preventDefault(){},stopPropagation(){}},entry,0);
    assert.equal(calls.length,['single','bulk','action-focus'].includes(mode)?1:0,mode);
    if(calls.length)assert.deepEqual(calls[0],mode==='bulk'?['delete_selected',undefined]:['delete',entry]);
  }
});

test('Default schedule time uses the scheduler zone, rounds up, and carries midnight',()=>{
  assert.equal(defaultScheduleLocal(new Date('2026-11-10T04:54:01Z'),'America/New_York'),'2026-11-10T00:00');
  assert.equal(defaultScheduleLocal(new Date('2026-11-09T14:20:00Z'),'America/New_York'),'2026-11-09T09:25');
});

test('Inline Schedule submits the selected live board and refuses a target switch during the read',async()=>{
  const calls=[],local={value:'2027-01-01T12:00',reportValidity:()=>true},repeat={value:'weekly'};
  const workspace={entryId:'selected-board',capabilities:{boards:[{entry_id:'selected-board'}]},_hass:{connection:{}},isConnected:true,
    draft:new Draft({}),readTransition:()=>({strategy:'classic'}),update(){},error:{}};
  const page={state:'ready',store_id:identity,generation:'1'};
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,scheduledMode:true,epoch:0,dialog:{open:false},
    inlineFields:{local,repeat},
    client:{generation:0,pending:null,list:async()=>page,change:async payload=>calls.push(payload)}});
  selectInline(workspace);
  await SchedulePanel.prototype.createInline.call(panel);
  assert.equal(calls.length,1);
  assert.equal(calls[0].definition.target_id,'selected-board');
  assert.equal(calls[0].definition.local,local.value);
  assert.equal(calls[0].definition.repeat,'weekly');
  const wait=deferred();
  panel.client.list=()=>wait.promise;
  const submission=SchedulePanel.prototype.createInline.call(panel);
  workspace.entryId='another-board';
  wait.resolve(page);
  await submission;
  assert.equal(calls.length,1);
});

test('Connected Playground schedule uses the admitted portable ID and rejects missing or changed mapping',async()=>{
  for(const mode of ['mapped','missing','changed','wrong-target']){
    const native='native-playground',calls=[],local={value:'2027-01-01T12:00',reportValidity:()=>true},repeat={value:'once'};
    const board={entry_id:native,shared_board:mode==='missing'?undefined:identity};
    const quiet={enabled:false,time_zone:'UTC',days:Array.from({length:7},(_,day)=>({day,enabled:false,start_minute:0,end_minute:0}))};
    const workspace={entryId:native,capabilities:{boards:[board]},_hass:{connection:{connected:true},async callWS(command){
      const {op}=JSON.parse(command.payload);
      return {payload:JSON.stringify({version:2,result:op==='policy'?{collection:identity,policy_revision:'1',role:null,group:null}:{collection:identity,revision:'1',quiet_hours:quiet}})};
    }},isConnected:true,draft:new Draft({}),readTransition:()=>({}),update(){},error:{}};
    selectInline(workspace);
    const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,scheduledMode:true,epoch:0,dialog:{open:false},
      inlineFields:{local,repeat},client:{generation:0,pending:null,
        async list(){if(mode==='changed')board.shared_board=requestId;return {state:'ready',connected:true,store_id:identity,generation:'1',targets:[{id:mode==='wrong-target'?requestId:identity}]};},
        async change(payload){calls.push(payload);return null;}}});
    await panel.createInline();
    assert.equal(calls.length,mode==='mapped'?1:0,mode);
    if(calls.length)assert.equal(calls[0].definition.target_id,identity);
  }
});

test('The shared inline Schedule controls retain separate mode, date and repeat for Note and Flagship',()=>{
  const toggle=()=>({attrs:{},getAttribute(key){return this.attrs[key];},setAttribute(key,value){this.attrs[key]=value;}});
  const workspace={send:{},update(){},capabilities:{boards:[{entry_id:'desk'},{entry_id:'small',product:'Note'}]}};
  selectInline(workspace,'desk');
  const local={value:''},repeat={value:'once'},now=toggle(),schedule=toggle();
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,inlineDrafts:new Map(),inlineTiming:{dataset:{}},
    inlineFields:{local,repeat,now,schedule,calendar:{sync(){}},suggestedDate:()=> '2027-01-01T12:00'}});
  panel.setInlineMode(true);local.value='2027-02-01T12:00';repeat.value='daily';
  selectInline(workspace,'small');panel.syncInlineMode();
  assert.equal(panel.scheduledMode,false);
  panel.setInlineMode(true);local.value='2027-03-01T12:00';repeat.value='weekly';
  assert.equal(schedule.getAttribute('aria-pressed'),'true');
  assert.equal(now.getAttribute('aria-pressed'),'false');
  selectInline(workspace,'desk');panel.syncInlineMode();
  assert.deepEqual([panel.scheduledMode,local.value,repeat.value],[true,'2027-02-01T12:00','daily']);
  selectInline(workspace,'small');panel.syncInlineMode();
  assert.deepEqual([panel.scheduledMode,local.value,repeat.value],[true,'2027-03-01T12:00','weekly']);
});

test('Note inline Schedule uses the real checkpoint owner and recovers a lost reply without replay',async()=>{
  const draft=new Draft({A:'A'},'Note');draft.type('A');
  const requests=[],local={value:'2027-01-01T12:00',reportValidity:()=>true},repeat={value:'weekly'};
  const note={active:true,canBrowse:true},hass={connection:{connected:true},user:{id:'inline-admin',is_admin:true}};
  note.snapshot={visible:true};
  const workspace={entryId:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,_hass:hass,draft,notePlayground:note,isConnected:true,error:{},update(){},
    readTransition(){assert.fail('Note cannot use Flagship transitions.');}};
  selectInline(workspace);
  const client=new ScheduleClient(()=>workspace._hass,new Set(['Blank','A']));
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,scheduledMode:true,epoch:0,dialog:{open:false},inlineFields:{local,repeat},client});
  const idForAnotherSchedule=identity;
  let row,committed,loseReply=false,hidden=false,wrongRow=false;
  hass.callWS=async command=>{
    if(command.action==='status')return {};
    assert.equal(command.type,'vestahome/schedules');
    const request=JSON.parse(command.payload);
    requests.push(request);
    if(request.op==='create'){
      row={id:wrongRow?idForAnotherSchedule:request.id,target:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',local:local.value,repeat:repeat.value,state:'active',zone:'UTC'};
      committed={request_id:request.request_id,revision:Number(request.generation)+1};
      if(loseReply)throw Error('synthetic lost reply');
    }
    if(request.op==='original')return {payload:JSON.stringify({revision:committed.revision,receipt:committed})};
    return {payload:JSON.stringify({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:!hidden,revision:committed?.revision??1,
      entries:row?[row]:[],...(request.op!=='list'?{receipt:committed}:{})})};
  };
  await panel.createInline();
  assert.equal(client.pendingNoteSchedule,null);
  assert.deepEqual(requests[1].definition,{target_id:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,local:local.value,repeat:'weekly',options:{},message:draft.message()});
  assert.equal(requests[1].generation,'1');
  hidden=true;await panel.createInline();assert.match(workspace.error.textContent,/unavailable/);
  hidden=false;loseReply=true;await panel.createInline();await panel.createInline();
  assert.match(workspace.error.textContent,/unresolved/);
  assert.equal(client.pendingNoteSchedule.request_id,committed.request_id);
  await client.reconcile({journal:'virtual-board'});
  assert.equal(client.pendingNoteSchedule,null);
  assert.deepEqual(requests.map(row=>row.op),['list','create','list','list','create','original','list']);
  assert.equal(requests.at(-2).operation,committed.request_id);

  loseReply=false;wrongRow=true;
  await panel.createInline();
  assert.equal(client.pendingNoteSchedule.request_id,committed.request_id);
  assert.match(workspace.error.textContent,/unresolved/);
  await panel.createInline();
  assert.deepEqual(requests.slice(-2).map(request=>request.op),['list','create']);
});

for(const product of ['Flagship','Note'])test(product+' inline scheduling rechecks transition options after a held list read',async()=>{
  const wait=deferred(),draft=new Draft({},product),target={entry_id:'native',product,publication_mode:'direct'};
  const options={strategy:'column',step_size:1},sent=[];
  const workspace={entryId:target.entry_id,_hass:{connection:{},user:{id:'inline-admin'}},draft,
    capabilities:{boards:[target]},
    readTransition:()=>options,isConnected:true,error:{},update(){}};
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,scheduledMode:true,epoch:0,dialog:{open:false},
    inlineFields:{local:{value:'2027-01-01T12:00',reportValidity:()=>true},repeat:{value:'once'}},
    client:{generation:0,list:()=>wait.promise,change(payload){sent.push(payload);}}});
  selectInline(workspace);
  const creating=panel.createInline();options.step_size=2;
  wait.resolve({state:'ready',store_id:identity,generation:1});
  await creating;
  assert.deepEqual(sent,[]);assert.ok(workspace.error.textContent);assert.equal(panel.working,false);
  await panel.createInline();assert.equal(sent.length,1);
  assert.equal(sent[0].definition.options.step_size,2);
});

test('Retired Note inline Schedule reads cannot dispatch after a draft edit or product switch',async()=>{
  for(const mode of ['draft','switch','authority']){
    const draft=new Draft({A:'A'},'Note'),local={value:'2027-01-01T12:00',reportValidity:()=>true},wait=deferred();
    const note={active:true,canBrowse:true};
    note.snapshot={visible:true};
    const workspace={entryId:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,_hass:{connection:{},user:{id:'inline-admin'}},draft,notePlayground:note,isConnected:true,error:{},update(){}};
    const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,scheduledMode:true,epoch:0,dialog:{open:false},
      inlineFields:{local,repeat:{value:'once'}},client:{generation:0,list:()=>wait.promise,change(){assert.fail('retired create');}}});
    selectInline(workspace);
    const creating=panel.createInline();
    if(mode==='draft')draft.type('A');else if(mode==='switch')selectInline(workspace);else note.canBrowse=false;
    wait.resolve({note:true,state:'ready',store_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,generation:4,targets:[{id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID}]});
    await creating;
    assert.equal(panel.working,false);
  }
});

test('Rotation inline scheduling shares the verified writer and retires stale authority before creating anything',async()=>{
  for(const mode of ['success','connection','epoch','generation','pending','unavailable','target','failure']){
    const calls=[],workspace={_hass:{connection:{}},capabilities:{boards:[{entry_id:'board'}]},isConnected:true,update(){}},definition={target_id:'board',message:{version:1,kind:'rotation',definition:{entries:[]}},local:'2027-01-01T12:00',repeat:'once',options:{}};
    const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,epoch:0,dialog:{open:false},client:{generation:0,pending:null,
      async list(){if(mode==='connection')workspace._hass.connection={};if(mode==='epoch')panel.epoch++;if(mode==='generation')this.generation++;if(mode==='pending')this.pending={request_id:requestId};return {state:mode==='unavailable'?'unavailable':'ready',store_id:identity,generation:'1',connected:false};},
      async change(payload){calls.push(payload);if(mode==='failure'){this.pending=payload;throw Error('lost reply');}return {state:'ready'};}}});
    if(mode==='target')panel.client.list=async()=>({state:'ready',connected:true,targets:[]});
    if(mode==='success')await panel.createRotationInline(definition,()=>{},null);else await assert.rejects(panel.createRotationInline(definition,()=>{},null));
    assert.equal(panel.working,false);assert.equal(calls.length,['success','failure'].includes(mode)?1:0,mode);
    if(calls.length){assert.equal(calls[0].definition,definition);assert.equal(calls[0].store_id,identity);assert.equal(calls[0].generation,'1');assert.ok(calls[0].request_id);}
    if(mode==='failure'){const original=panel.client.pending;await assert.rejects(panel.createRotationInline(definition,()=>{},null));assert.equal(panel.client.pending,original);assert.equal(calls.length,1);}
  }
});

test('Schedule recovery stores a fingerprint only and survives disconnect and reload',async()=>{
  const wait=deferred(),listeners=new Map(),connection={addEventListener:(key,fn)=>listeners.set(key,fn),removeEventListener:key=>listeners.delete(key)};
  let dispatched;
  const hass={connection,user:{is_admin:true,id:'test'},callWS:command=>{dispatched=JSON.parse(command.payload);return wait.promise;}};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  const payload={op:'create',store_id:identity,generation:'1',request_id:requestId,id:identity,definition:{target_id:'synthetic',local:'2027-01-01T12:00',repeat:'once',message:message(),options:{}}};
  const page={store_id:identity,generation:'1',entries:[]};
  const action=client.change(payload,{page});payload.definition.message.bits[0][0]='A';listeners.get('disconnected')();wait.resolve(response('committed'));await assert.rejects(action);
  assert.equal(dispatched.definition.message.bits[0][0],'Blank');
  assert.deepEqual(Object.keys(client.pending).sort(),['fingerprint','op','request_id','store_id']);
  assert.match(client.pending.fingerprint,/^[0-9a-f]{64}$/);
  assert.deepEqual(new ScheduleClient(()=>hass,new Set(['Blank'])).pending,client.pending);
  assert.ok(Object.isFrozen(client.pending));assert.equal(listeners.size,0);
});
test('Pending manual publication is checked by reading the original outcome without issuing a new send',async()=>{
  let outcome='pending';const calls=[],hass={connection:{},user:{is_admin:true,id:'test'},callWS:async command=>{
    const request=JSON.parse(command.payload);calls.push(request);
    const reply=response(outcome);
    if(request.op==='original')reply.payload=JSON.stringify({...JSON.parse(reply.payload),original_outcome:outcome});
    return reply;
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank'])),payload={op:'publish_now',request_id:requestId,store_id:identity,generation:'1',id:identity,revision:1,confirm:true,override_quiet:false};
  const page={store_id:identity,generation:'1',entries:[{id:identity,revision:1,state:'missed'}]};
  await assert.rejects(client.change({...payload,revision:2},{page}),{code:'invalid_schedule_response'});
  await assert.rejects(client.change(payload,{page}),{code:'schedule_action_pending'});
  await assert.rejects(client.reconcile(),{code:'schedule_action_pending'});
  assert.ok(client.pending);outcome='blocked';
  const original={op:'original',request:client.pending};
  assert.equal((await client.reconcile()).publication_outcome,'blocked');
  assert.deepEqual(calls,[payload,original,original,{op:'list'}]);assert.equal(client.pending,null);
});
test('A missing Schedule original cannot be acknowledged against a newer list revision',async()=>{
  const original={op:'delete',request_id:requestId,store_id:identity,fingerprint:'a'.repeat(64)};
  const calls=[],hass={connection:{},user:{is_admin:true,id:'test'},callWS:async command=>{
    const request=JSON.parse(command.payload);calls.push(request.op);
    if(request.op==='original')return {payload:JSON.stringify({
      state:'ready',store_id:identity,generation:'2',operation_id:requestId,original_outcome:null,
    })};
    return {payload:JSON.stringify({...JSON.parse(response('published').payload),generation:'3'})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));
  client.localOriginals.retain(client.localOriginals.key,original);
  const first=await client.reconcile();
  assert.equal(first.originalMissing,requestId);
  assert.equal(first.generation,'3');
  assert.equal((await client.reconcile({reviewed:first})).originalMissing,requestId);
  assert.equal(client.pending,original);
  assert.deepEqual(calls,['original','list','original','list']);
});
test('Quiet-hours refusal never silently retries and a subsequent explicit request carries only its one-send approval',async()=>{
  const calls=[],callbacks=[],connection={connected:true,addEventListener(){},removeEventListener(){},subscribeMessage:async callback=>{callbacks.push(callback);return()=>{};}};
  const hass={connection,user:{is_admin:true,id:'test'},callWS:async command=>{calls.push(command);if(calls.length===1)throw Object.assign(new Error('synthetic refusal'),{code:'quiet_hours'});return {publish_status:'acknowledged',operation:command.operation};}};
  const session=new BoardSession(()=>{});await session.connect(hass,'synthetic',new Set(['Blank','A']));callbacks[0]({sequence:1,state:{current:message(),read_success:true,stale:false,publish_status:'idle',readback_status:'idle'}});
  const draft=new Draft({A:'A'});await publishBoardDraft(session,draft);assert.equal(calls.length,1);assert.equal(session.quietBlocked,true);assert.match(session.notice,/blocked/);
  await publishBoardDraft(session,draft,undefined,{quiet_override:true});assert.equal(calls.length,1);
  await publishBoardDraft(session,draft,undefined,{},{confirm:async()=>true});assert.equal(calls.length,2);assert.equal(calls[1].quiet_override,true);assert.equal(session.quietBlocked,false);session.disconnect();
});
