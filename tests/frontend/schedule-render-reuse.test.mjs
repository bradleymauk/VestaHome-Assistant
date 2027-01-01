import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {scheduleRenderFixture} from './schedule-render-fixture.mjs';
import {captureScheduleScope,scheduleProjection,ScheduleClient} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {noteBoardIdentity,VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

const fixture=action=>withRecordDom(async document=>{
  const f=scheduleRenderFixture(document);
  const storage=new Map(),previous=Object.getOwnPropertyDescriptor(globalThis,'sessionStorage');
  Object.defineProperty(globalThis,'sessionStorage',{configurable:true,value:{
    getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key),
  }});
  try{await action(f);}
  finally{
    if(previous)Object.defineProperty(globalThis,'sessionStorage',previous);
    else delete globalThis.sessionStorage;
    f.cleanup();
  }
});
const choice=row=>row.querySelector('.schedule-select');
const action=(row,kind)=>row.querySelector(`[data-schedule-action="${kind}"]`);
const deferred=()=>{let resolve;return {promise:new Promise(yes=>{resolve=yes;}),resolve};};
const blankFrame=(rows,columns)=>({version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('Blank'))});

test('Resume on an expired one-off opens Edit and only a fresh review dispatches',()=>fixture(async({panel,adopt,host,writes})=>{
  const edits=[],requests=[];
  panel.editEntry=entry=>edits.push(entry.id);
  panel.changeRow=(_page,id,op,fields)=>requests.push({id,op,fields});
  panel.run=callback=>callback();
  const id=panel.page.entries[0].id;
  const resume=()=>action(host.children[panel.page.entries.findIndex(entry=>entry.id===id)],'resume').onclick();
  adopt(page=>Object.assign(page.entries[0],{state:'paused',repeat:'once',local:'2001-01-01T01:00'}));
  await resume();
  assert.deepEqual(edits,[id]);assert.deepEqual(requests,[]);
  adopt(page=>Object.assign(page.entries.find(row=>row.id===id),{local:'2099-01-01T01:00',revision:2}));
  assert.deepEqual(requests,[]);assert.deepEqual(writes,[]);
  await resume();
  assert.deepEqual(requests,[{id,op:'resume',fields:{id,revision:2}}]);
}));

test('Resume checks the row destination again and keeps the list available during sending',()=>fixture(async({panel,adopt,host,writes})=>{
  const state={publish_status:'sending'};
  panel.workspace.session={entryId:'physical-a',state};
  panel.workspace.capabilities.boards=[{entry_id:'physical-a',shared_board:'target-a',name:'Front'}];
  const id=panel.page.entries[0].id;
  adopt(page=>Object.assign(page.entries[0],{state:'paused',repeat:'daily'}));
  panel.client.change=async(command,{review})=>{review();writes.push(command);return null;};
  const resume=()=>action(host.children[panel.page.entries.findIndex(entry=>entry.id===id)],'resume').onclick();
  await resume();
  assert.deepEqual(writes,[]);
  assert.equal(panel.readFailed,false);
  state.publish_status='acknowledged';
  await resume();
  assert.deepEqual(writes.map(command=>command.op),['resume']);
}));

function prepareEditor(panel){
  const fields=new Map();
  panel.edit.querySelector=selector=>{
    if(!fields.has(selector)){
      const node=document.createElement(selector==='[data-target]'?'select':'input');
      fields.set(selector,node);panel.edit.append(node);
    }
    return fields.get(selector);
  };
  panel.editCalendar={sync(){},button:document.createElement('button')};
  panel.edit.show=()=>{panel.edit.open=true;};
  panel.edit.close=()=>{panel.edit.open=false;};
  panel.paintContent=()=>{};
  return panel.edit.querySelector('[data-target]');
}

function editScenario(f,product,rotation,connected,{virtual=false,timingOnly=false}={}){
  const {panel}=f,page=panel.page,entry=page.entries[0],note=product==='Note';
  const make=(id,p=product)=>({entry_id:'native-'+id,shared_board:connected?id:undefined,name:id,product:p,
    publication_mode:connected?'connected':'direct',virtual:id==='original'&&virtual});
  const original=make('original'),other=make('other'),opposite=make('opposite',note?'Flagship':'Note');
  const boards=[original,other,opposite];
  const ledgerId=board=>connected?board.shared_board:board.entry_id;
  const special=note&&virtual;
  const target=special?(rotation?VIRTUAL_NOTE_PLAYBACK_TARGET_ID:VIRTUAL_NOTE_WORKSPACE_TARGET_ID):ledgerId(original);
  if(!connected)delete page.collection;
  Object.assign(page,{connected,note:special&&!rotation,targets:boards.map(board=>({id:ledgerId(board),name:board.name,product:board.product}))});
  if(special&&rotation&&connected)page.note_rotation_available=true;
  if(special&&!rotation)page.targets=[{id:target,name:'Playground Assistant Note',product:'Note'}];
  const row=Object.assign(entry,{target_id:target,content_kind:rotation?'rotation':'board',can_retime:timingOnly,
    private:timingOnly,redacted:timingOnly,can_edit:!timingOnly,own_group:!timingOnly});
  const workspace=panel.workspace;
  workspace.capabilities.boards=boards.filter(board=>!(special&&board.product==='Note'&&board.virtual));
  if(special)workspace.boardSettings={boards:[{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',visible:true,available:true,virtual:true,name:'Virtual'}]};
  panel.client.connected=connected;
  if(note&&!virtual)panel.scheduleScope=captureScheduleScope(original);
  const frame=note?blankFrame(3,15):blankFrame(6,22);
  const message=rotation?{kind:'rotation',version:1,definition:note?{product,version:2}:{version:1}}
    :note&&!virtual?{kind:'board',product,version:1,frame}:frame;
  const quiet={enabled:false,time_zone:'UTC',days:Array.from({length:7},(_,day)=>({day,enabled:false,start_minute:0,end_minute:0}))};
  workspace._hass.callWS=async wire=>{
    const {op}=JSON.parse(wire.payload);
    const result=op==='policy'?{collection:page.collection,policy_revision:'1',role:null,group:null}
      :{collection:page.collection,revision:'1',quiet_hours:quiet};
    return {payload:JSON.stringify({version:2,result})};
  };
  panel.client.request=async request=>{f.reads.push(request);return {...row,message,options:{}};};
  panel.client.change=async(request,{review})=>{review();f.writes.push(request);return null;};
  return {row,original,other,target,ledgerId,picker:prepareEditor(panel)};
}

for(const product of ['Flagship','Note'])for(const rotation of [false,true])for(const connected of [false,true]){
  const label=[product,rotation?'Rotation':'Board',connected?'shared':'native'].join(' ');
  for(const virtual of [false,true])test(label+(virtual?' virtual':' physical')+' edit respects product and reviewed scope',()=>fixture(async f=>{
    const {panel}=f,{row,picker,target,ledgerId,other}=editScenario(f,product,rotation,connected,{virtual});
    await panel.editEntry(row);
    const permitted=!(virtual&&!connected&&rotation);
    const expected=product==='Note'&&virtual
      ?!permitted?[]:rotation?[ledgerId(other),target]:[target]
      :[...(permitted?[target]:[]),ledgerId(other)];
    assert.deepEqual(picker.options.map(option=>option.value),expected);
    assert.equal(picker.value,target);
    if(permitted&&expected.includes(ledgerId(other)))picker.value=ledgerId(other);
    await panel.save();
    assert.equal(f.writes.length,permitted?1:0);
    if(permitted){
      assert.equal(f.writes[0].op,'edit');
      assert.equal(Object.hasOwn(f.writes[0],'confirmed'),connected);
      assert.equal(f.writes[0].definition.target_id,picker.value);
    }
  }));
  test(label+' rechecks only the edited destination during publication',()=>fixture(async f=>{
    const {panel}=f;
    const workspace=panel.workspace,state={publish_status:'idle',readback_status:'idle'};
    workspace._hass.user={is_admin:true,id:'operator'};
    f.adopt();
    const {row,original,other,picker,ledgerId}=editScenario(f,product,rotation,connected);
    workspace.session={entryId:original.entry_id,state};
    await panel.editEntry(row);
    assert.ok(panel.edit.open);
    state.readback_status='pending';
    await panel.save();
    assert.deepEqual(f.writes,[]);
    assert.ok(panel.edit.open);
    state.readback_status='matched';
    const key='vestahome.direct-publication.'+JSON.stringify(['operator',product,original.entry_id]);
    sessionStorage.setItem(key,JSON.stringify({operation:'pending'}));
    await panel.save();
    assert.deepEqual(f.writes,[]);
    picker.value=ledgerId(other);
    await panel.save();
    assert.deepEqual(f.writes.map(write=>write.definition.target_id),[ledgerId(other)]);
    assert.ok(sessionStorage.getItem(key));
  }));
  for(const state of ['hidden','replaced'])test(label+' refuses '+state+' selection on Save',()=>fixture(async f=>{
    const {panel}=f,{row,original}=editScenario(f,product,rotation,connected);
    await panel.editEntry(row);
    assert.ok(panel.edit.open);
    if(state==='hidden')original.visible=false;
    else original.shared_board='replacement';
    await panel.save();
    assert.deepEqual(f.writes,[]);
  }));
  if(connected)test(label+' timing-only edit does not read contents or expose cross-product choices',()=>fixture(async f=>{
    const {panel}=f,{row,picker,target}=editScenario(f,product,rotation,connected,{timingOnly:true});
    await panel.editEntry(row);
    assert.deepEqual(f.reads,[]);
    assert.deepEqual(picker.options.map(option=>option.value),[target,'other']);
    await panel.save();
    assert.equal(f.writes[0].op,'retime');
    assert.deepEqual(Object.keys(f.writes[0].definition).sort(),['local','repeat','target_id']);
  }));
}

test('First virtual Rotation creation uses the visible reviewed target without an existing edit grant',()=>fixture(async f=>{
  const {panel}=f,{target}=editScenario(f,'Note',true,true,{virtual:true});
  panel.page.entries=[];
  panel.page.note_rotation_available=false;
  const message={kind:'rotation',version:1,definition:{product:'Note',version:2}};
  await panel.createCapturedInline({target_id:target,message,local:'2027-01-01T12:00',repeat:'once',options:{}},()=>{});
  assert.deepEqual(f.writes.map(change=>[change.op,change.definition.target_id]),[['create',target]]);
}));

test('Visible Playground metadata cannot grant a Rotation edit, but a verified physical alternative remains usable',()=>fixture(async f=>{
  const {panel}=f,{row,picker,other,ledgerId}=editScenario(f,'Note',true,true,{virtual:true});
  panel.page.note_rotation_available=false;
  await panel.editEntry(row);
  assert.deepEqual(picker.options.map(option=>option.value),[ledgerId(other)]);
  picker.value=ledgerId(other);
  await panel.save();
  assert.deepEqual(f.writes.map(change=>change.definition.target_id),[ledgerId(other)]);
}));

test('A virtual Rotation edit loses its destination when availability disappears before Save',()=>fixture(async f=>{
  const {panel}=f,{row}=editScenario(f,'Note',true,true,{virtual:true});
  await panel.editEntry(row);
  delete panel.page.note_rotation_available;
  await panel.save();
  assert.deepEqual(f.writes,[]);
  assert.equal(panel.edit.open,true);
}));

test('Authorized physical Note Rotation can move to Playground, with visibility rechecked at Save',()=>fixture(async f=>{
  const {panel}=f,{row,picker}=editScenario(f,'Note',true,true);
  panel.workspace.boardSettings={boards:[{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',visible:true,available:true,virtual:true,name:'Virtual'}]};
  panel.page.note_rotation_available=true;
  await panel.editEntry(row);
  assert.ok(picker.options.some(option=>option.value===VIRTUAL_NOTE_PLAYBACK_TARGET_ID));
  picker.value=VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
  panel.workspace.boardSettings.boards[0].visible=false;
  await panel.save();
  assert.deepEqual(f.writes,[]);
}));

test('A held physical Note Rotation read cannot open an editor for a replacement binding',()=>fixture(async f=>{
  const {panel}=f,{row,original}=editScenario(f,'Note',true,true);
  const wait=deferred();
  panel.client.request=()=>wait.promise;
  const reading=panel.editEntry(row);
  original.shared_board='replacement';
  wait.resolve({...row,message:{kind:'rotation',definition:{product:'Note'}}});
  await reading;
  assert.equal(panel.edit.open,false);
  assert.deepEqual(f.writes,[]);
}));

test('Only missed one-offs are reschedulable across native Note, native general and shared Schedule rows',()=>fixture(async f=>{
  const [first,second]=f.page.entries;
  const client=new ScheduleClient(()=>f.panel.workspace._hass,f.panel.workspace.values);
  const notePage=client.readNotePage({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:4,visible:true,
    entries:[null,first.id].map((series,i)=>({id:i?second.id:first.id,series,target:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,
      product:'Note',local:first.local,repeat:'once',state:'missed',zone:'UTC',reason:'startup_overdue'}))});
  assert.deepEqual(notePage.entries.map(row=>row.series_id),[first.id,first.id]);
  for(const page of [notePage,{...f.page,connected:false,collection:undefined},f.page,{...notePage,collection:f.page.collection}]){
    for(const [index,entry] of notePage.entries.entries()){
      const record=page.note?entry:{...first,...entry,target_id:first.target_id};
      const row=f.panel.createScheduleRow(page,{...record,can_edit:true,can_cancel:true},index,null);
      assert.equal(action(row,'edit').disabled,index===1);
      assert.equal(action(row,'delete').disabled,false);
      if(!page.collection&&!page.connected)assert.equal(action(row,'publish_now').disabled,false);
      else assert.ok(!action(row,'publish_now'));
      const timingOnly=f.panel.createScheduleRow(page,{...record,redacted:true,can_edit:false,can_retime:true},index,null);
      assert.equal(action(timingOnly,'edit').disabled,index===1);
      const denied=f.panel.createScheduleRow(page,{...record,redacted:true,can_edit:false,can_cancel:undefined},index,null);
      assert.equal(action(denied,'edit').disabled,true);
      assert.equal(action(denied,'delete').disabled,Boolean(page.collection));
    }
  }
}));

for(const scenario of ['authority loss','one generation advance','repeated generation advances'])test(
  'Schedule preview recovery after '+scenario,()=>fixture(async f=>{
  const {panel,host,page}=f,hass=panel.workspace._hass;
  const commands=[];
  let policy='1',library='1',generation='1',firstPoint=true;
  hass.user={id:'synthetic-admin',is_admin:true};
  hass.callWS=async request=>{
    if(request.action==='status')return {connected:true};
    const {op,id}=JSON.parse(request.payload);commands.push(op);
    let result;
    if(op==='policy')result={collection:page.collection,generation:library,policy_revision:policy,role:null,group:null};
    else if(op==='schedules')result={...page,generation,targets:undefined};
    else if(op==='schedule_get'){
      result={collection:page.collection,generation,entry:{...page.entries.find(row=>row.id===id),message:blankFrame(6,22),options:{}}};
      if(firstPoint||scenario==='repeated generation advances'){
        firstPoint=false;
        if(scenario==='authority loss')policy='2';
        else{library=String(Number(library)+1);generation=String(Number(generation)+1);}
      }
    }else assert.fail('A preview recovery must not write.');
    return {payload:JSON.stringify({version:2,result})};
  };
  panel.client=new ScheduleClient(()=>hass,new Set(['Blank']));
  panel.adopt(await panel.client.list());
  const oldRow=host.children[0],oldDelete=action(oldRow,'delete');
  await f.select(0);
  await panel.previewRequest?.work;
  if(scenario==='authority loss'){
    assert.equal(panel.page,null);assert.equal(host.children.length,0);assert.equal(panel.client.reader.scope,null);
    await oldDelete.onclick();
    assert.equal(commands.filter(op=>op==='schedules').length,1);
    assert.equal(commands.filter(op=>op==='schedule_get').length,1);
  }else{
    const blocked=scenario==='repeated generation advances';
    assert.equal(panel.page.generation,'2');assert.equal(panel.readFailed,blocked);assert.equal(host.children[0],oldRow);
    assert.equal(Boolean(oldRow.querySelector('.schedule-inline-preview')),!blocked);assert.equal(oldDelete.disabled,blocked);
    assert.equal(commands.filter(op=>op==='schedules').length,2);
    assert.equal(commands.filter(op=>op==='schedule_get').length,2);
  }
}));

for(const changed of ['unrelated','content','timing','no-proof'])test('Virtual Note draft across '+changed+' Schedule update',()=>fixture(async f=>{
  const {panel}=f,hass=panel.workspace._hass,submitted=[];
  const {id}=panel.page.entries[0],otherId=panel.page.entries[1].id;
  const frame=blankFrame(3,15),local='2035-01-01T12:00',fingerprint='a'.repeat(64);
  let revision=3,note={id,target:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',local,repeat:'once',state:'active',zone:'UTC',
    ...(changed==='no-proof'?{}:{frame_fingerprint:fingerprint})};
  const other={...note,id:otherId};
  hass.user={id:'synthetic-admin',is_admin:true};
  hass.callWS=async wire=>{
    if(wire.action==='status')return {};
    const request=JSON.parse(wire.payload);
    const reply={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision,visible:true,entries:revision===3?[note]:[note,other]};
    if(request.op==='get')return {payload:JSON.stringify({...reply,row_id:id,frame})};
    if(request.installation)return {payload:JSON.stringify({installation:{state:'uninitialized'},target:reply})};
    if(request.op==='edit'){
      submitted.push(request);assert.equal(request.generation,'4');
      const entries=reply.entries.map(entry=>entry.id===request.id
        ? {...entry,local:request.definition.local,repeat:request.definition.repeat}
        : entry);
      revision=5;
      note=entries.find(entry=>entry.id===request.id);
      return {payload:JSON.stringify({...reply,entries,revision,receipt:{request_id:request.request_id,revision}})};
    }
    assert.equal(request.op,'list');return {payload:JSON.stringify(reply)};
  };
  panel.client=new ScheduleClient(()=>hass,new Set(['Blank']));
  panel.workspace.notePlayground={available:true};
  panel.scheduleScope=captureScheduleScope(noteBoardIdentity());
  await panel.refresh();
  const original=panel.page;
  prepareEditor(panel);
  panel.beginEdit({id,definition:{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,message:(await panel.readScheduleCapture(original,id)).message}});
  const draft=panel.capture;
  panel.edit.querySelector('[data-local]').value='2035-01-02T12:00';
  panel.edit.querySelector('[data-repeat]').value='weekly';
  revision=4;
  if(changed==='content')note={...note,frame_fingerprint:'b'.repeat(64)};
  if(changed==='timing')note={...note,repeat:'daily'};
  await panel.refresh();
  assert.equal(panel.capture,draft);
  assert.equal(panel.edit.querySelector('[data-repeat]').value,'weekly');
  const ready=changed==='unrelated';
  assert.equal(draft.scope===panel.page,ready);
  assert.equal(panel.edit.querySelector('[data-submit]').disabled,!ready);
  await panel.save();
  assert.equal(submitted.length,ready?1:0);
  if(ready){
    assert.equal(submitted[0].definition.local,'2035-01-02T12:00');
    assert.equal(submitted[0].definition.repeat,'weekly');
    assert.equal(panel.page.entries.find(entry=>entry.id===id).repeat,'weekly');
    assert.equal(panel.page.entries.find(entry=>entry.id===otherId).repeat,'once');
    assert.equal(panel.client.pendingNoteSchedule,null);
  }
}));

test('Unchanged connected Schedule still allocates and paints nothing',()=>fixture(async f=>{
  await f.select();const before=f.stats(),page=f.panel.page,preview=f.host.querySelector('.schedule-inline-preview');
  f.panel.adopt(structuredClone(page));assert.equal(f.panel.page,page);assert.deepEqual(f.stats(),before);assert.equal(f.host.querySelector('.schedule-inline-preview'),preview);
}));

test('An authorized failed Schedule read retains preview, selection and scroll and pauses all writes until retry',()=>fixture(async f=>{
  const {panel,host,root}=f,row=host.children[0];
  await f.select(0);
  choice(row).focus({preventScroll:true});
  const page=panel.page,preview=row.querySelector('.schedule-inline-preview'),offset=host.scrollTop;
  panel.client.list=async()=>{throw Object.assign(new Error(),{code:'connected_schedule_read_superseded',olderGeneration:true});};
  panel.client.verifyScheduleDisplay=async(previous,current)=>previous===page&&current();
  await panel.observe();
  assert.equal(panel.page,page);assert.equal(row.querySelector('.schedule-inline-preview'),preview);
  assert.equal(root.activeElement,choice(row));assert.equal(host.scrollTop,offset);
  assert.equal(action(row,'delete').disabled,true);assert.equal(choice(row).disabled,false);
  await action(row,'delete').onclick();await panel.cancelEntries([page.entries[0]]);
  assert.deepEqual(f.writes,[]);assert.equal(panel.readFailed,true);
  panel.client.list=async()=>structuredClone(page);
  await panel.observe();
  assert.equal(panel.page,page);assert.equal(panel.readFailed,false);assert.equal(action(row,'delete').disabled,false);
  assert.equal(panel.q('[data-status]').textContent,'');
  assert.equal(row.querySelector('.schedule-inline-preview'),preview);
}));

test('A failed editor refresh preserves the draft until retry and clears it when access is lost',()=>fixture(async f=>{
  const {panel,host}=f,page=panel.page,controls=new Map();
  panel.edit.querySelector=selector=>{
    if(!controls.has(selector))controls.set(selector,{});
    return controls.get(selector);
  };
  panel.edit.close=()=>{panel.edit.open=false;};
  panel.edit.open=true;
  const draft=panel.capture={id:page.entries[0].id,scope:page,connection:panel.workspace._hass.connection,
    epoch:panel.epoch,definition:{local:'2027-01-02T10:00'}};
  panel.client.verifyScheduleDisplay=async(_,current)=>current();
  panel.client.list=async()=>{throw new Error('synthetic read failure');};
  await panel.refresh();
  assert.equal(panel.capture,draft);assert.equal(panel.edit.open,true);assert.equal(host.children.length,32);
  assert.equal(panel.edit.querySelector('[data-submit]').disabled,true);
  assert.equal(panel.edit.querySelector('[data-refresh-editor]').hidden,false);
  await panel.save();assert.deepEqual(f.writes,[]);
  panel.client.list=async()=>structuredClone(page);
  await panel.refresh();
  assert.equal(panel.capture,draft);assert.equal(panel.edit.querySelector('[data-submit]').disabled,false);
  assert.equal(panel.edit.querySelector('[data-refresh-editor]').hidden,true);
  panel.client.list=async()=>{throw Object.assign(new Error(),{code:'unauthorized'});};
  panel.client.verifyScheduleDisplay=()=>assert.fail('An explicit denial must clear the display.');
  await panel.refresh();
  assert.equal(panel.capture,null);assert.equal(panel.edit.open,false);assert.equal(host.children.length,0);
  assert.deepEqual(f.writes,[]);
}));

test('One changed row retains every wrapper/action and the unchanged selected preview, focus and scroll',()=>fixture(async f=>{
  await f.select();const rows=[...f.host.children],button=action(rows[0],'edit'),preview=f.host.querySelector('.schedule-inline-preview'),before=f.stats();
  f.root.activeElement=button;f.host.scrollTop=235;f.host.scrollLeft=19;
  f.adopt(page=>{page.entries[0].state='missed';page.entries[0].revision++;});
  assert.equal(f.stats().created-before.created,18);assert.equal(f.stats().paints-before.paints,1);
  assert.ok(f.host.children.every((row,index)=>row===rows[index]));assert.equal(action(rows[0],'edit'),button);
  assert.equal(f.host.querySelector('.schedule-inline-preview'),preview);assert.equal(f.root.activeElement,button);assert.equal(f.host.scrollTop,235);assert.equal(f.host.scrollLeft,19);
  assert.equal(f.panel.selectedId,f.page.entries.at(-1).id);assert.equal(f.panel.scheduleRows.size,32);
}));

test('Cancellation selection retains only surviving eligible schedules and its eligible anchor',()=>fixture(async f=>{
  const ids=f.page.entries.slice(0,4).map(row=>row.id);f.panel.cancelSelection=new Set(ids);f.panel.cancelAnchor=ids[3];
  f.adopt(page=>{page.entries[0].can_cancel=false;page.entries[1].state='claimed';page.entries.splice(2,1);});
  assert.deepEqual([...f.panel.cancelSelection],[ids[3]]);assert.equal(f.panel.cancelAnchor,ids[3]);assert.equal(f.panel.bulkCancel.hidden,true);
  f.adopt(page=>{page.entries.find(row=>row.id===ids[3]).can_cancel=false;});assert.equal(f.panel.cancelSelection.size,0);assert.equal(f.panel.cancelAnchor,null);
}));

test('In-place metadata changes cannot bypass permission and preview invalidation on the unchanged-page path',()=>fixture(async f=>{
  await f.select(0);f.panel.cancelSelection=new Set([f.panel.page.entries[0].id]);
  f.panel.page.entries[0].state='claimed';f.panel.adopt(f.panel.page);f.panel.controls();
  assert.equal(action(f.host.children[0],'delete').disabled,true);assert.equal(action(f.host.children[0],'edit').disabled,true);
  assert.equal(f.panel.cancelSelection.size,0);assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
}));

test('Changed focused author metadata falls back to the retained selection button without scrolling',()=>fixture(async f=>{
  const row=f.host.children[0];f.root.activeElement=row.querySelector('.author-badge');f.host.scrollTop=235;f.host.scrollLeft=19;
  f.adopt(page=>{page.entries[0].author='<New author>';page.entries[0].author_accent='#22C55E';});
  assert.equal(f.root.activeElement,choice(row));assert.equal(choice(row).querySelector('.author-badge').getAttribute('aria-label'),'<New author>');
  assert.equal(f.host.scrollTop,235);assert.equal(f.host.scrollLeft,19);
}));

test('Remaining multi-selection hides row actions and the retained preview without losing it',()=>fixture(async f=>{
  await f.select();const preview=f.host.querySelector('.schedule-inline-preview'),ids=f.page.entries.slice(-2).map(row=>row.id);
  f.panel.cancelSelection=new Set(ids);f.panel.cancelAnchor=ids[0];f.adopt();
  assert.deepEqual([...f.panel.cancelSelection],ids);assert.equal(f.panel.bulkCancel.hidden,false);assert.equal(preview.hidden,true);
  assert.ok(f.host.children.every(row=>row.querySelector('.schedule-actions').hidden));
  f.panel.cancelSelection=new Set([ids[1]]);f.panel.syncCancelSelection();assert.equal(preview.hidden,false);assert.equal(f.host.querySelector('.schedule-inline-preview'),preview);
}));

test('Ctrl-click adds to the ordinary selection and shrinking reads only the surviving preview',()=>fixture(async f=>{
  await f.select(0);
  const [a,b]=f.host.children,old=a.querySelector('.schedule-inline-preview');
  await choice(b).onclick({ctrlKey:true});
  assert.deepEqual([...f.panel.cancelSelection],[a.dataset.identity,b.dataset.identity]);
  assert.equal(old.hidden,true);assert.equal(choice(a).getAttribute('aria-expanded'),'false');
  await choice(a).onclick({ctrlKey:true});
  assert.equal(a.querySelector('.schedule-inline-preview'),null);
  assert.equal(choice(a).getAttribute('aria-selected'),'false');
  assert.equal(choice(b).getAttribute('aria-selected'),'true');
  assert.equal(choice(b).getAttribute('aria-expanded'),'true');
  assert.equal(f.reads.at(-1).id,b.dataset.identity);
  await choice(b).onclick({ctrlKey:true});
  assert.equal(choice(b).getAttribute('aria-selected'),'false');
  assert.equal(choice(b).getAttribute('aria-expanded'),'false');
  assert.deepEqual(f.writes,[]);
}));

test('Scheduled edit opens inside the schedule surface and clears the read-only preview',()=>fixture(async f=>{
  await f.select(0);
  const {panel,host}=f;
  host.after(panel.edit);
  panel.edit.show=()=>{panel.edit.open=true;};
  panel.edit.showModal=()=>assert.fail('Schedule editing must stay in the Schedule surface');
  panel.presentEditor();
  assert.equal(panel.edit.parentElement,panel.dialog);
  assert.equal(panel.edit.open,true);
  assert.equal(host.inert,true);
  assert.equal(host.querySelector('.schedule-inline-preview'),null);
  assert.equal(choice(host.children[0]).getAttribute('aria-expanded'),'false');
  panel.edit.querySelector('[data-cancel]').onclick=()=>panel.edit.close();
  panel.manager.cancelKey({key:'Escape',preventDefault(){},stopPropagation(){}});
  assert.equal(panel.edit.open,false);
  assert.equal(panel.dialog.open,true);
  assert.deepEqual(f.writes,[]);
}));

test('Rapid Ctrl-click while a preview read is pending keeps selection and paints only the survivor',()=>fixture(async f=>{
  const [a,b]=f.host.children,original=f.panel.client.request,held=deferred(),started=deferred();
  f.panel.client.request=async request=>{if(request.id===a.dataset.identity){started.resolve();await held.promise;}return original(request);};
  const open=f.select(0);
  await started.promise;
  await choice(b).onclick({ctrlKey:true});
  assert.equal(f.panel.cancelSelection.size,2);
  const shrink=choice(a).onclick({ctrlKey:true});
  assert.equal(choice(a).getAttribute('aria-selected'),'false');
  assert.equal(choice(b).getAttribute('aria-selected'),'true');
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
  held.resolve();
  await Promise.all([open,shrink]);
  assert.equal(a.querySelector('.schedule-inline-preview'),null);
  assert.equal(choice(b).getAttribute('aria-expanded'),'true');
  assert.deepEqual(f.reads.map(read=>read.id),[a.dataset.identity,b.dataset.identity]);
  assert.deepEqual(f.writes,[]);
}));

test('Schedule edit marks the current row action only after a verified response',()=>fixture(async f=>{
  const {panel,host}=f,id=panel.page.entries[0].id;
  const definition={target_id:'target-a',local:'2027-01-01T12:00',repeat:'daily',message:blankFrame(6,22)};
  panel.workspace.capabilities.boards=[{entry_id:'target-a',name:'Synthetic board'}];
  panel.page.connected=panel.client.connected=false;delete panel.page.collection;
  let adopted;
  panel.adopt=page=>{adopted=page;};
  prepareEditor(panel);
  panel.beginEdit({id,definition});
  const response=deferred();
  panel.client.change=async request=>{f.writes.push(request);return response.promise;};
  const save=panel.save();
  assert.equal(panel.edit.open,true);
  assert.equal(action(host.children[0],'edit').dataset.savedFeedback,undefined);
  assert.equal(f.writes[0].op,'edit');
  const verified=structuredClone(panel.page);
  response.resolve(verified);
  await save;
  assert.equal(adopted,verified);
  assert.equal(panel.edit.open,false);
  assert.equal(action(host.children[0],'edit').dataset.savedFeedback,'');
  action(host.children[0],'edit').closest('dialog').listeners.get('close')();
}));

test('Four cancellation settlement preserves survivor preview, action focus and scroll through foreground cleanup',()=>fixture(async f=>{
  await f.select();const rows=[...f.host.children],button=action(rows.at(-1),'edit'),preview=f.host.querySelector('.schedule-inline-preview');
  f.panel.cancelSelection=new Set(f.panel.page.entries.slice(0,4).map(row=>row.id));
  f.panel.ask('delete_selected');
  f.panel.page.entries[2].revision++;
  await f.panel.confirmChoice();assert.equal(f.writes.length,0);
  f.panel.ask('delete_selected');
  const before=f.stats();
  f.root.activeElement=button;f.host.scrollTop=235;f.host.scrollLeft=19;
  await f.panel.confirmChoice();await f.panel.confirmChoice();
  assert.equal(f.host.children.length,28);assert.equal(f.stats().created,before.created);assert.equal(f.stats().paints,before.paints);
  assert.ok(f.host.children.every((row,index)=>row===rows[index+4]));assert.equal(f.host.querySelector('.schedule-inline-preview'),preview);
  assert.equal(f.root.activeElement,button);assert.equal(f.host.scrollTop,235);assert.equal(f.host.scrollLeft,19);
  assert.equal(f.writes.length,1);assert.equal(f.writes[0].op,'delete_selected');assert.equal(f.writes[0].entries.length,4);assert.equal(f.panel.scheduleRows.size,28);
}));

test('Single cancellation reviews the exact row, dismisses without writing and discards a stale review',()=>fixture(async f=>{
  const row=f.host.children[0],button=action(row,'delete'),id=f.panel.page.entries[0].id;
  f.adopt();button.onclick();assert.equal(f.panel.confirm.open,true);assert.equal(f.writes.length,0);
  f.panel.confirm.close();await f.panel.confirmChoice();assert.equal(f.writes.length,0);
  button.onclick();f.adopt(page=>{page.entries[0].revision++;});
  await f.panel.confirmChoice();assert.equal(f.writes.length,0);
  button.onclick();f.panel.page.entries[0].revision++;
  await f.panel.confirmChoice();assert.equal(f.writes.length,0);
  button.onclick();await f.panel.confirmChoice();await f.panel.confirmChoice();
  assert.equal(f.writes.length,1);assert.equal(f.writes[0].generation,'3');assert.equal(f.writes[0].id,id);
  const remaining=f.host.children[0],cancel=action(remaining,'delete');
  f.adopt(page=>{page.entries[0].can_cancel=false;page.entries[0].can_edit=false;});
  assert.equal(cancel.disabled,true);assert.equal(action(remaining,'edit').disabled,true);await cancel.onclick();assert.equal(f.writes.length,1);
  f.adopt(page=>{page.entries[0].can_cancel=true;page.entries[0].can_edit=true;page.entries[0].state='claimed';});
  assert.equal(cancel.disabled,true);await cancel.onclick();assert.equal(f.writes.length,1);
}));

test('Retimed-only permissions update current action semantics without replacing the focus target',()=>fixture(async f=>{
  const button=action(f.host.children[0],'edit');f.adopt(page=>{Object.assign(page.entries[0],{own_group:false,can_edit:false,can_retime:true});});
  assert.equal(action(f.host.children[0],'edit'),button);assert.equal(button.disabled,false);assert.equal(button.title,'Edit timing and target');
}));

test('A newly redacted selected row removes private preview and attribution, denies reads and writes',()=>fixture(async f=>{
  await f.select(0);const row=f.host.children[0],reads=f.reads.length;
  f.adopt(page=>{Object.assign(page.entries[0],{private:true,redacted:true,own_group:false,can_edit:false,can_cancel:false,creator_computer:null,author:null,author_accent:null});});
  assert.equal(f.host.children[0],row);assert.equal(row.querySelector('.schedule-inline-preview'),null);assert.equal(choice(row).querySelector('.author-badge'),null);
  assert.ok(choice(row).querySelector('[data-board-status="private"]'));assert.equal(action(row,'edit').disabled,true);assert.equal(action(row,'delete').disabled,true);
  await choice(row).onclick({});assert.equal(f.reads.length,reads);await action(row,'delete').onclick();assert.equal(f.writes.length,0);
}));

test('Opening a captured private schedule uses the same preview permission as selecting it',()=>fixture(async f=>{
  f.adopt(page=>{
    page.entries[0].private=true;
    Object.assign(page.entries[1],{private:true,redacted:true,creator_computer:null,author:null,author_accent:null});
  });
  const [allowed,redacted]=f.panel.page.entries;
  await f.panel.selectCapturedSchedule(allowed.id);
  assert.equal(f.reads.at(-1).id,allowed.id);
  assert.ok(f.host.children[0].querySelector('.schedule-inline-preview'));
  const reads=f.reads.length;
  await f.panel.selectCapturedSchedule(redacted.id);
  assert.equal(f.panel.selectedId,redacted.id);
  assert.equal(f.reads.length,reads);
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
}));

test('Target and display/special-bit changes cannot leave stale glyphs or preview pixels',()=>fixture(async f=>{
  await f.select();const before=f.stats().paints;f.adopt(page=>{page.targets[0].name='Workshop renamed';});
  assert.equal(f.stats().paints-before,16);assert.equal(f.host.children[0].querySelector('.schedule-device-bit').children[0].textContent,'W');
  f.panel.workspace.capabilities.display.W='Changed';f.panel.adopt(structuredClone(f.panel.page));
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);assert.equal(f.host.children[0].querySelector('.schedule-device-bit').children[0].textContent,'Changed');
  await f.select();f.panel.workspace.specialBit='Degree';f.panel.adopt(structuredClone(f.panel.page));assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
}));

test('A revised selected schedule refills its preview independently of later observation',()=>fixture(async f=>{
  await f.select();
  const preview=f.host.querySelector('.schedule-inline-preview'),selected=f.panel.selectedId;
  const read=f.panel.client.request;
  let release,entered;
  const held=new Promise(resolve=>{release=resolve;}),started=new Promise(resolve=>{entered=resolve;});
  f.panel.client.request=async request=>{if(request.generation==='2'){entered();await held;}return read(request);};
  f.panel.client.list=async()=>{
    const page=structuredClone(f.panel.page);
    page.generation='3';page.entries.at(-1).revision++;
    return page;
  };
  f.adopt(page=>{page.entries.at(-1).revision++;});
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
  try{
    await started;
    assert.equal(await f.panel.observe(),true);
    assert.equal(f.panel.selectedId,selected);
    assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
  }finally{release();}
  await choice(f.host.children.at(-1)).previewRead;
  assert.ok(f.host.querySelector('.schedule-inline-preview'));
  assert.notEqual(f.host.querySelector('.schedule-inline-preview'),preview);
  assert.deepEqual(f.reads.map(row=>row.generation),['1','2','3']);
}));

test('A revised selected Note schedule uses the same automatic preview refill',()=>fixture(async f=>{
  f.panel.scheduleScope=captureScheduleScope(noteBoardIdentity());
  const entry={...f.page.entries[0],target_id:'note-target'};
  const notePage={note:true,state:'ready',generation:1,store_id:'note-target',
    entries:[entry],targets:[{id:'note-target',name:'Note'}]};
  const revisions=[];
  f.panel.client.request=async request=>{
    revisions.push(request.generation);
    return {message:{version:1,product:'Note',rows:3,columns:15,
      bits:Array.from({length:3},()=>Array(15).fill('Blank'))}};
  };
  f.panel.adopt(notePage);
  await f.select(0);
  const preview=f.host.querySelector('.schedule-inline-preview');
  assert.ok(preview);
  f.panel.adopt({...notePage,generation:2,entries:[{...entry,revision:2}]});
  await choice(f.host.children[0]).previewRead;
  assert.equal(f.panel.selectedId,entry.id);
  assert.ok(f.host.querySelector('.schedule-inline-preview'));
  assert.notEqual(f.host.querySelector('.schedule-inline-preview'),preview);
  assert.deepEqual(revisions,[1,2]);
}));

for(const product of ['Flagship','Note'])test(product+' Schedule interleaves kinds by local due time and cancels only the selected rows',()=>fixture(async f=>{
  const {panel,host}=f;
  if(product==='Note'){
    panel.scheduleScope=captureScheduleScope({product:'Note',entry_id:'physical'});
    panel.workspace.capabilities.boards=[{entry_id:'physical',product:'Note',shared_board:'target-a'}];
  }
  const entries=panel.page.entries.slice(0,4).map((row,i)=>Object.freeze({...row,target_id:'target-a',
    local:'2027-01-01T'+['11:00','09:00','10:00','12:00'][i],content_kind:i<2?'board':'rotation',
    state:i===3?'claimed':'active'}));
  const wire=Object.freeze({...panel.page,generation:'2',entries:Object.freeze(entries)});
  panel.adopt(wire);panel.controls();
  const expected=[entries[1],entries[2],entries[0],entries[3]];
  assert.deepEqual(host.children.map(row=>row.dataset.identity),expected.map(row=>row.id));
  assert.deepEqual(panel.page.entries,expected);
  assert.equal(action(host.children[3],'delete').disabled,true);
  await choice(host.children[0]).onclick({ctrlKey:true});
  await choice(host.children[1]).onclick({shiftKey:true});
  assert.deepEqual([...panel.cancelSelection],expected.slice(0,2).map(row=>row.id));
  panel.ask('delete_selected');assert.equal(panel.confirm.open,true);
  panel.confirm.close();await panel.confirmChoice();assert.equal(f.writes.length,0);
  panel.ask('delete_selected');await panel.confirmChoice();await panel.confirmChoice();
  assert.equal(f.writes.length,1);
  assert.equal(f.writes[0].generation,wire.generation);
  assert.deepEqual(f.writes[0].entries,expected.slice(0,2).map(({id,revision})=>({id,revision})));
  assert.deepEqual(host.children.map(row=>row.dataset.identity),expected.slice(2).map(row=>row.id));
}));

for(const product of ['Note','Flagship'])test(product+' Manage combines all authorized targets, preserves private placeholders and cancels through the reviewed journal',()=>fixture(async f=>{
  const shared=structuredClone(f.panel.page),rotation=shared.entries[0];
  rotation.target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID;rotation.content_kind='rotation';
  const board={...shared.entries[1],target_id:'note-target',content_kind:'board'};
  const timing={...shared.entries[2],redacted:true,private:true,can_edit:false,can_cancel:false};
  const other=shared.entries[3];
  shared.entries=[rotation,timing,other];
  const boardScope={note:true,state:'ready',collection:shared.collection,policy_revision:shared.policy_revision,
    generation:1,store_id:'note-target',entries:[board],targets:[{id:'note-target',name:'Note'}]};
  f.panel.workspace.notePlayground={available:true};
  f.panel.scheduleScope=captureScheduleScope(product==='Note'?noteBoardIdentity():{entry_id:'flagship',product});
  f.panel.client.list=async({includeVirtual})=>{assert.equal(includeVirtual,true);return scheduleProjection({...shared,entries:shared.entries.filter(row=>!f.writes.some(change=>change.id===row.id))},boardScope);};
  await f.panel.refresh();
  assert.deepEqual(f.panel.page.entries,[rotation,board,timing,other]);
  assert.equal(f.host.children.length,4);
  assert.equal(action(f.host.children[2],'delete').disabled,true);
  assert.equal(f.panel.dialog.querySelector('.note-schedule-kind'),null);
  await f.panel.cancelEntries([shared.entries[1]]);
  await f.panel.cancelEntries([rotation,board]);
  assert.equal(f.writes.length,0);
  await f.panel.cancelEntries([rotation]);
  assert.equal(f.writes.length,1);
  assert.equal(f.writes[0].id,rotation.id);
  assert.equal(f.writes[0].store_id,shared.store_id);
  assert.equal(f.writes[0].confirmed,true);
  assert.equal(f.host.children.length,3);
}));

for(const product of ['Flagship','Note'])test(product+' Manage keeps its initial native Schedule observation valid while its own transport is busy',()=>fixture(async({panel})=>{
  const hass=panel.workspace._hass,store=crypto.randomUUID();
  panel.workspace.isConnected=true;
  panel.workspace.notePlayground={available:true};
  hass.user={id:'native-observation',is_admin:true};
  let reads=0;
  hass.callWS=async wire=>{
    if(wire.action==='status')return {shared_execution:false};
    const request=JSON.parse(wire.payload);
    assert.equal(request.op,'list');
    assert.deepEqual(request,{op:'list',installation:true});
    const result={target:{revision:4,entries:[],visible:true,target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID},
      installation:{state:'ready',store_id:store,generation:String(++reads),entries:[],
        quiet:{enabled:false,periods:Array.from({length:7},()=>({enabled:false,start:'22:00',end:'07:00'}))}}};
    return {payload:JSON.stringify(result)};
  };
  panel.client=new ScheduleClient(()=>hass,new Set(['Blank']));
  panel.scheduleScope=captureScheduleScope(product==='Note'?noteBoardIdentity():{product,entry_id:'native'});
  await panel.refresh();
  assert.equal(panel.page.generation,'1');
  panel.client.busy=true;
  assert.equal(panel.observe(),undefined);
  panel.client.busy=false;
  await panel.observe();
  assert.equal(panel.readFailed,false);
  assert.equal(panel.page.generation,'2');
  assert.equal(reads,2);
}));

for(const product of ['Flagship','Note'])test(product+' restarted mixed Schedule checks only the reviewed journal and keeps the other original',()=>fixture(async({panel})=>{
  const boardId=crypto.randomUUID(),localId=crypto.randomUUID(),store=crypto.randomUUID(),calls=[];
  const hass=panel.workspace._hass;
  let statusReads=0;
  panel.workspace.notePlayground={available:true};
  hass.user={id:'mixed-restart'+product,is_admin:true};
  hass.callWS=async wire=>{
    if(wire.action==='status'){statusReads++;return {shared_execution:false};}
    const request=JSON.parse(wire.payload),board=request.product==='Note';
    calls.push([request.op,board?request.operation:request.request?.request_id]);
    assert.ok(['list','original'].includes(request.op),'Recovery cannot resend');
    const target={revision:4,receipt:null,entries:[],visible:true,target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID};
    const installation={state:'ready',store_id:store,generation:'7',operation_id:localId,original_outcome:'committed',entries:[],
        quiet:{enabled:false,periods:Array.from({length:7},()=>({enabled:false,start:'22:00',end:'07:00'}))}};
    return {payload:JSON.stringify(request.installation?{installation,target}:board?target:installation)};
  };
  const first=new ScheduleClient(()=>hass,new Set(['Blank']));
  first.noteOriginals.retain(first.noteOriginals.key,{request_id:boardId,revision:4});
  first.localOriginals.retain(first.localOriginals.key,{op:'quiet',request_id:localId,store_id:store,fingerprint:'a'.repeat(64)});
  panel.client=new ScheduleClient(()=>hass,new Set(['Blank']));
  panel.scheduleScope=captureScheduleScope(product==='Note'?noteBoardIdentity():{product,entry_id:'native'});
  await panel.refresh();
  assert.equal(statusReads,1);
  assert.equal(panel.schedulePending.request_id,boardId);
  await panel.run(()=>panel.reconcileScheduleOriginal());
  assert.equal(panel.page.originalMissing,boardId);
  assert.equal(panel.q('[data-review-original]').hidden,false);
  panel.ask('acknowledge_original');
  assert.equal(panel.confirm.open,true);
  await panel.confirmChoice();
  assert.equal(panel.page.originalMissing,undefined);
  assert.equal(panel.schedulePending.request_id,localId);
  assert.equal(panel.q('[data-review-original]').hidden,true);
  await panel.run(()=>panel.reconcileScheduleOriginal());
  assert.equal(panel.schedulePending,null);
  assert.deepEqual(calls.filter(([op])=>op!=='list'),[['original',boardId],['original',boardId],['original',localId]]);
}));

test('Reordering rows rebinds keyboard indices without changing selected identity',()=>fixture(async f=>{
  await f.select();const selected=f.panel.selectedId,last=f.host.children.at(-1);f.adopt(page=>{page.entries.unshift(page.entries.pop());});
  assert.equal(f.host.children[0],last);assert.equal(f.panel.selectedId,selected);
  const label=choice(last);label.onkeydown({target:label,currentTarget:label,key:'ArrowDown',ctrlKey:true,preventDefault(){}});
  assert.equal(f.root.activeElement,choice(f.host.children[1]));
}));

test('Removing a focused schedule selects a nearby surviving schedule without changing scroll',()=>fixture(async f=>{
  await f.select(5);f.root.activeElement=action(f.host.children[5],'delete');f.host.scrollTop=235;
  f.adopt(page=>{page.entries.splice(5,1);});assert.equal(f.panel.selectedId,f.page.entries[6].id);assert.equal(f.host.scrollTop,235);
  assert.equal(f.root.activeElement,action(f.host.children[5],'delete'));
}));

test('New policy, store, epoch or connection cannot reuse the prior protected row context',()=>fixture(async f=>{
  for(const change of [page=>{page.policy_revision='2';},page=>{page.store_id=f.page.executor;},page=>{page.executor=f.page.collection;},()=>{f.panel.epoch++;},()=>{f.panel.workspace._hass.connection={connected:true};}]){
    const previous=f.host.children[0];await f.select();f.adopt(change);assert.notEqual(f.host.children[0],previous);assert.equal(f.host.querySelector('.schedule-inline-preview'),null);
  }
}));

for(const failure of [false,true])test('Retired preview '+(failure?'failures':'replies')+' preserve current rows and focus',()=>fixture(async f=>{
  const pending=deferred();f.panel.client.request=async()=>{
    const reply=await pending.promise;
    if(failure)throw Object.assign(new Error('Retired preview'),{code:'connected_schedules_unavailable'});
    return reply;
  };
  const row=f.host.children[0],reading=f.panel.selectEntry(f.panel.page.entries[0],row,choice(row));
  await Promise.resolve();f.adopt();f.panel.selectedId=f.panel.page.entries[1].id;const next=choice(f.host.children[1]);f.root.activeElement=next;
  pending.resolve({message:{bits:Array.from({length:6},()=>Array(22).fill('Blank'))}});await reading;
  assert.equal(f.host.querySelector('.schedule-inline-preview'),null);assert.equal(f.root.activeElement,next);
  assert.ok(f.panel.page.entries.length>1);
}));

test('A definitely unsent checkpoint failure keeps the reviewed Schedule and editor',()=>fixture(async f=>{
  await f.select();
  const {panel,host}=f,page=panel.page,rows=[...host.children];
  panel.edit.open=true;
  panel.handleScheduleActionFailure({code:'schedule_checkpoint_unavailable'});
  assert.equal(panel.page,page);
  assert.deepEqual([...host.children],rows);
  assert.equal(panel.edit.open,true);
  assert.match(panel.edit.querySelector('[data-error]').textContent,/no schedule change was sent/i);
  assert.equal(f.writes.length,0);
}));

test('Failure and disconnect release all row/preview records while retaining the pending original',()=>fixture(async f=>{
  await f.select();const receipt={operation:'synthetic-original'};f.panel.client.pending=receipt;f.panel.client.writer.pending=receipt;
  await f.panel.cancelEntries(f.panel.page.entries.slice(0,4));assert.equal(f.writes.length,0);
  f.panel.handleScheduleActionFailure({code:'schedules_unavailable'});assert.equal(f.panel.scheduleRows,null);assert.equal(f.host.children.length,0);assert.equal(f.panel.bulkCancel.hidden,true);
  assert.equal(f.panel.client.pending,receipt);assert.equal(f.panel.client.writer.pending,receipt);
  f.panel.adopt(structuredClone(f.page));f.panel.closeDisconnected();assert.equal(f.panel.scheduleRows,null);assert.equal(f.host.children.length,0);assert.equal(f.panel.client.pending,receipt);
}));

test('Not-ready and empty pages retire obsolete rows and cancellation selection safely',()=>fixture(async f=>{
  f.panel.cancelSelection=new Set(f.page.entries.slice(0,2).map(row=>row.id));f.adopt(page=>{page.state='uninitialized';page.entries=[];});
  assert.equal(f.panel.scheduleRows,null);assert.equal(f.host.children.length,0);assert.equal(f.panel.cancelSelection.size,0);
  f.panel.adopt({...structuredClone(f.page),entries:[]});assert.equal(f.panel.scheduleRows.size,0);assert.equal(f.host.children.length,0);
}));
