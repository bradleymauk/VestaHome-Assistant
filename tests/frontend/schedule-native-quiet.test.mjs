import {noteBoardIdentity} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import test from 'node:test';
import './library-session.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {SharedQuietHoursPanel} from '../../custom_components/vestahome/frontend/shared-quiet-hours-panel.js';
import {captureScheduleScope,ScheduleClient,SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {withRecordDom,recordNode} from './record-test-dom.mjs';

function installation(document,id){
  document.createTextNode=text=>Object.assign(recordNode(),{textContent:text});
  const page={state:'ready',store_id:'00000000-0000-4000-8000-000000000001',generation:'4',entries:[],
    quiet:{enabled:false,periods:Array.from({length:7},(_,i)=>({enabled:true,start:i===6?'22:30':'20:00',end:'07:00'}))}};
  const status={state:'ready',connected:true,shared_execution:false},commands=[];
  const hass={connection:{},user:{id,is_admin:true},config:{time_zone:'America/Chicago'},callWS:async command=>{
    if(command.action==='status')return {...status};
    if(command.type!=='vestahome/schedules')throw Error('Shared storage unavailable');
    const request=JSON.parse(command.payload);commands.push(request);
    if(request.op==='quiet'){
      page.generation=String(Number(page.generation)+1);page.quiet=request.quiet;
      if(hass.loseReply)throw Error('Lost reply');
      return {payload:JSON.stringify({...page,operation_id:request.request_id})};
    }
    if(request.op==='original')return {payload:JSON.stringify({state:'ready',store_id:page.store_id,
      generation:page.generation,operation_id:request.request.request_id,original_outcome:'committed'})};
    assert.equal(request.op,'list');
    return {payload:JSON.stringify(page)};
  }};
  const editor=()=>{
    const workspace={hass,isConnected:true,schedulePanel:{client:new ScheduleClient(()=>hass,new Set(['Blank']))}};
    return new SharedQuietHoursPanel({workspace,q:()=>recordNode(),pageName:'scheduling',dialog:{open:true}});
  };
  return {editor,hass,page,commands,status};
}

test('Unpaired Settings opens and saves the native policy with the reviewed generation, including Sunday overnight',()=>withRecordDom(async document=>{
  const {editor,commands,page}=installation(document,'quiet-edit'),panel=editor();
  await panel.open();assert.equal(panel.feedback.textContent,'');assert.equal(panel.rows.length,7);
  assert.equal(panel.rows[0].start.value,'20:00');assert.equal(panel.rows[6].start.value,'22:30');
  panel.enabled.checked=true;panel.rows[6].end.value='06:15';panel.rows[0].check.checked=false;
  panel.lock();assert.equal(panel.saveButton.disabled,false);await panel.save();
  assert.equal(panel.feedback.textContent,'');assert.equal(panel.dirty(),false);
  assert.deepEqual(commands.map(c=>c.op),['list','quiet']);assert.equal(commands[1].generation,'4');
  assert.equal(commands[1].store_id,page.store_id);assert.equal(page.quiet.periods[0].enabled,false);
  assert.deepEqual(page.quiet.periods[6],{enabled:true,start:'22:30',end:'06:15'});
  panel.close();const next=editor();await next.open();assert.equal(next.enabled.checked,true);
  assert.equal(next.rows[6].end.value,'06:15');next.close();
}));

test('Lost native Quiet Hours reply survives reopening and checks the exact original once without resending',()=>withRecordDom(async document=>{
  const {editor,hass,commands}=installation(document,'quiet-recover'),panel=editor();
  await panel.open();hass.loseReply=true;panel.enabled.checked=true;await panel.save();
  const pending=panel.client.pending;assert.equal(pending.request_id,commands[1].request_id);panel.close();
  const next=editor();await next.open();assert.equal(next.originalButton.hidden,false);assert.equal(next.saveButton.disabled,true);
  await next.originalButton.onclick();assert.equal(next.feedback.textContent,'');assert.equal(next.originalButton.hidden,true);
  assert.equal(next.enabled.checked,true);assert.deepEqual(commands.map(c=>c.op),['list','quiet','list','original','list']);
  assert.deepEqual(commands[3].request,pending);next.close();
}));

test('A virtual Note schedule has no authority to write Quiet Hours or claim its original',()=>withRecordDom(async document=>{
  const {editor,hass,page,commands}=installation(document,'quiet-note-scope'),panel=editor();
  await panel.open();
  const client=panel.workspace.schedulePanel.client;
  await assert.rejects(client.saveNativePolicy({...page,note:true,nativePolicy:page},page.quiet,()=>true));
  assert.deepEqual(commands.map(c=>c.op),['list']);
  hass.loseReply=true;panel.enabled.checked=true;await panel.save();
  const pending=panel.client.pending;panel.close();
  const next=new ScheduleClient(()=>hass,new Set(['Blank']));
  const view=Object.assign(Object.create(SchedulePanel.prototype),{client:next,scheduleScope:captureScheduleScope(noteBoardIdentity()),
    scheduleReadCurrent:()=>()=>true,readSchedulePage:async()=>({entries:[]})});
  assert.equal(view.recovery.journal,'installation');
  assert.deepEqual(view.schedulePending,pending);
  assert.equal(view.scheduleWriteBlocked,true);
  const virtual={active:true,canBrowse:true,snapshot:{visible:true}},physical={entry_id:'desk',product:'Note'};
  view.scheduledMode=true;
  view.workspace={selectedBoard:{readiness:{schedule:true}},capabilities:{boards:[{entry_id:'lobby'},physical]}};
  const select=note=>{
    view.workspace.notePlayground=note===virtual?virtual:null;
    view.workspace.entryId=note===virtual?noteBoardIdentity().entry_id:note?.entry_id??'lobby';
    return view.canSubmitInline();
  };
  for(const note of [virtual,physical,null]){
    assert.equal(select(note),false);
    await view.createInline();
  }
  assert.equal(next.pendingNoteSchedule,null);
  await assert.rejects(next.change({op:'delete',confirm:true,request_id:crypto.randomUUID(),
    store_id:page.store_id,generation:4},{page:{note:true,store_id:page.store_id,generation:4}}),
    {code:'schedule_action_pending'});
  await view.reconcileScheduleOriginal();
  assert.deepEqual(commands.map(c=>c.op),['list','quiet','original','list']);
  assert.deepEqual(commands[2].request,pending);
  assert.equal(view.scheduleWriteBlocked,false);
  for(const note of [virtual,physical,null])assert.equal(select(note),true);
  const original={request_id:crypto.randomUUID(),revision:4};
  next.noteOriginals.retain(next.noteCheckpointKey,original);
  assert.equal(view.schedulePending,original);
  assert.equal(select(virtual),false);
  assert.equal(select(physical),true);
  assert.equal(select(null),true);
  assert.equal(next.pending,null);
}));

test('A failed status refresh retires the previous native policy instead of reopening its editor',()=>withRecordDom(async document=>{
  const {editor,hass,commands}=installation(document,'quiet-refresh'),panel=editor();
  await panel.open();assert.equal(panel.rows.length,7);
  hass.callWS=async()=>{throw Error('Disconnected');};
  await panel.open();assert.ok(panel.feedback.textContent);assert.equal(panel.saveButton.disabled,true);
  assert.equal(panel.rows.length,0);assert.equal(panel.client.current,null);
  assert.deepEqual(commands.map(c=>c.op),['list']);panel.close();
}));

test('Shared failure, changed ownership and non-admin access cannot open a native write path',()=>withRecordDom(async document=>{
  const {editor,hass,status,commands}=installation(document,'quiet-authority'),panel=editor();
  delete status.shared_execution;
  await panel.open();assert.equal(panel.rows.length,0);assert.ok(panel.feedback.textContent);assert.equal(commands.length,0);
  status.shared_execution=false;hass.user.is_admin=false;
  await panel.open();assert.equal(commands.length,0);assert.equal(panel.saveButton.disabled,true);
  hass.user.is_admin=true;await panel.open();assert.equal(panel.rows.length,7);
  panel.enabled.checked=true;delete status.shared_execution;await panel.save();
  assert.deepEqual(commands.map(c=>c.op),['list']);assert.ok(panel.feedback.textContent);panel.close();
}));

test('Quiet Hours editing is available in Settings and absent from Schedule management',()=>{
  const schedule=readFileSync(new URL('../../custom_components/vestahome/frontend/schedule-panel.js',import.meta.url),'utf8');
  const settings=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  assert.doesNotMatch(schedule,/data-policy-save|data-quiet-enabled/);
  assert.match(settings,/new SharedQuietHoursPanel\(this\)/);
  assert.match(schedule,/reviewScheduleQuietHours\(quiet,definition/);
});
