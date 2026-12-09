import test from 'node:test';
import assert from 'node:assert/strict';
import {SharedQuietHoursClient,quietSnapshot,quietPolicy,QUIET_TEXT as T} from '../../custom_components/vestahome/frontend/shared-quiet-hours-client.js';
import {quietScheduleBlocked,reviewScheduleQuietHours} from '../../custom_components/vestahome/frontend/quiet-schedule-review.js';
import {SharedQuietHoursPanel} from '../../custom_components/vestahome/frontend/shared-quiet-hours-panel.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
const collection='11111111-1111-4111-8111-111111111111',group='22222222-2222-4222-8222-222222222222';
const policy=()=>({enabled:true,time_zone:'UTC',days:Array.from({length:7},(_,day)=>({day,enabled:true,start_minute:1200,end_minute:420}))});
const page=(revision='1',quiet=policy(),operation)=>({collection,revision,quiet_hours:quiet,...(operation?{operation}:{})});
function editor(){
  const panel=Object.create(SharedQuietHoursPanel.prototype),inputs=[];
  Object.assign(panel,{client:{current:page(),canEdit:true,pending:null},enabled:{checked:true},rows:policy().days.map(day=>({index:day.day,check:{checked:day.enabled},start:{value:'20:00'},end:{value:'07:00'}})),body:{querySelectorAll:()=>inputs},form:{setAttribute(){}},saveButton:{},refreshButton:{},originalButton:{}});
  return panel;
}

test('Quiet Hours skips its scroll frame in Tab order, preserves saved times and retires old picker controls',()=>withRecordDom(document=>{
  document.createTextNode=text=>Object.assign(recordNode(),{textContent:text});
  const panel=editor();panel.body=recordNode();panel.form=recordNode('form');panel.workspace={hass:{locale:{language:'en-US'}}};
  panel.saveButton=recordNode('button');panel.refreshButton=recordNode('button');panel.originalButton=recordNode('button');
  panel.draw();assert.equal(panel.body.querySelector('.shared-quiet-week').tabIndex,-1);
  assert.equal(panel.rows.length,7);assert.ok(panel.rows.every(row=>row.start.value==='20:00'&&row.end.value==='07:00'));
  assert.equal(panel.body.querySelectorAll('select').length,0);
  const old=panel.rows[0].start,button=old.parentElement.querySelector('button');
  panel.draw();assert.equal(old.syncQuietTimePicker,undefined);assert.equal(button.onclick,null);
}));

test('Quiet Hours review admits only a changed valid weekly draft and retains disabled-day times',()=>{
  const panel=editor();panel.lock();assert.equal(panel.saveButton.disabled,true);
  panel.rows[1].start.value='21:00';panel.lock();assert.equal(panel.saveButton.disabled,false);assert.equal(panel.proposal().days[1].start_minute,1260);
  panel.rows[1].end.value='21:00';panel.lock();assert.equal(panel.saveButton.disabled,true);
  panel.rows[1].check.checked=false;panel.lock();assert.equal(panel.saveButton.disabled,false);
  panel.rows[1].start.value='';panel.lock();assert.equal(panel.saveButton.disabled,true);
  panel.rows[1].start.value='21:00';panel.client.canEdit=false;panel.lock();assert.equal(panel.saveButton.disabled,true);
  panel.client.canEdit=true;panel.client.pending={};panel.lock();assert.equal(panel.saveButton.disabled,true);assert.equal(panel.originalButton.hidden,false);
});

test('Quiet Hours saves a captured changed draft directly without a review dialog',async()=>{
  const panel=editor();let calls=0;panel.epoch=0;panel.active=()=>true;
  panel.client.save=async proposed=>{calls++;assert.equal(proposed.days[0].start_minute,1260);};
  panel.run=action=>action();
  await panel.save();assert.equal(calls,0);
  panel.rows[0].start.value='21:00';await panel.save();assert.equal(calls,1);assert.equal(panel.confirmation,undefined);
  panel.client.pending={};await panel.save();assert.equal(calls,1);
});

test('Quiet Hours declines a changed policy while waiting for foreground admission',async()=>{
  const panel=editor();panel.epoch=0;panel.active=()=>true;panel.rows[0].start.value='21:00';
  panel.client.save=()=>assert.fail('The stale policy cannot be saved.');
  panel.run=async action=>{panel.client.current=page('2');await assert.rejects(action(),{message:T.session});};
  await panel.save();
});

test('Quiet Hours waits for the admitted board-settings read and closing withdraws waiting work',async()=>{
  for(const retired of [false,true]){
    const panel=editor();let release,calls=0;const pending=new Promise(resolve=>release=resolve);
    Object.assign(panel,{epoch:0,settings:{boards:{readWork:pending},dialog:{open:true},pageName:'scheduling'},workspace:{isConnected:true},feedback:{setAttribute(){}},draw(){}});
    const work=panel.run(async()=>{calls++;});await Promise.resolve();assert.equal(calls,0);assert.equal(panel.busy,true);
    if(retired){panel.epoch++;panel.busy=false;}release();await work;assert.equal(calls,retired?0:1);assert.equal(panel.busy,false);
  }
});
function fixture(handler=()=>page(),role=null){
  const calls=[],identity={collection,policy_revision:'0',role,group:role?group:null},hass={connection:{connected:true},callWS:async command=>{const request=JSON.parse(command.payload);calls.push(request);return {payload:JSON.stringify({version:2,result:request.op==='policy'?{...identity}:await handler(request)})};}};
  return {calls,identity,hass,client:new SharedQuietHoursClient(()=>hass)};
}
test('Quiet policy is strict and overnight windows use inclusive start/exclusive end',()=>{
  assert.ok(quietPolicy(policy()));assert.equal(quietScheduleBlocked(policy(),'2027-01-03T20:00'),true);assert.equal(quietScheduleBlocked(policy(),'2027-01-04T06:59'),true);assert.equal(quietScheduleBlocked(policy(),'2027-01-04T07:00'),false);
  assert.equal(quietScheduleBlocked({...policy(),enabled:false},'2027-01-04T22:00'),false);
  for(const bad of [{...policy(),credential:'canary'},{...policy(),time_zone:'Not/AZone'},{...policy(),days:[]},{...policy(),days:policy().days.map(row=>({...row,end_minute:1200}))}])assert.throws(()=>quietPolicy(bad));
  assert.throws(()=>quietSnapshot({...page(),operation:group},collection));assert.throws(()=>quietSnapshot(page('01'),collection));
});
test('Reads never initialize, write, publish or apply local settings and roles control edits',async()=>{
  for(const role of [null,'Admin','User','Owner']){const {client,calls}=fixture(undefined,role);await client.refresh();assert.equal(client.canEdit,role===null||role==='Admin');assert.deepEqual(calls.map(row=>row.op),['policy','quiet_hours','policy']);if(!client.canEdit)await assert.rejects(client.save({...policy(),enabled:false}));assert.equal(calls.length,3);}
});
test('Reviewed policy CAS save carries no board metadata and refreshes current state',async()=>{
  let saved=false;const {client,calls}=fixture(request=>{if(request.op==='quiet_hours_update'){saved=true;return page('2',request.quiet_hours,request.operation);}return saved?page('2',{...policy(),enabled:false}):page();});
  await client.refresh();await client.save({...policy(),enabled:false});assert.equal(client.current.revision,'2');assert.equal(client.pending,null);
  const writes=calls.filter(row=>row.op==='quiet_hours_update');assert.equal(writes.length,1);assert.deepEqual(Object.keys(writes[0]).sort(),['collection','op','operation','quiet_hours','revision','version']);assert.equal(writes[0].revision,'1');
});
test('Lost reply blocks new changes and exact original recovery never resends',async()=>{
  let saved;const {client,calls}=fixture(request=>{if(request.op==='quiet_hours_update'){saved=page('2',request.quiet_hours,request.operation);throw Error('lost');}return request.op==='quiet_hours_original'?saved:saved?{collection,revision:'3',quiet_hours:{...policy(),enabled:false}}:page();});
  await client.refresh();await assert.rejects(client.save({...policy(),enabled:false}));assert.ok(client.pending);await assert.rejects(client.save({...policy(),enabled:false}));await client.original();assert.equal(client.pending,null);assert.equal(client.current.revision,'3');assert.equal(calls.filter(row=>row.op==='quiet_hours_update').length,1);
});
test('Missing or mismatched originals and connection changes remain held',async()=>{
  let original=null;const {client,hass,calls}=fixture(request=>request.op==='quiet_hours_original'?original:request.op==='quiet_hours_update'?Promise.reject(Error('lost')):page());
  await client.refresh();await assert.rejects(client.save({...policy(),enabled:false}));await assert.rejects(client.original(),{message:T.missing});
  original=page('2',policy(),client.pending.operation);await assert.rejects(client.original());assert.ok(client.pending);
  const before=calls.length;hass.connection={connected:true};await assert.rejects(client.original(),{message:T.session});assert.equal(calls.length,before);
});
test('Live role changes retire the old editor before dispatch and close rejects late reads',async()=>{
  const {client,identity,calls}=fixture(undefined,'Admin');await client.refresh();identity.role='User';identity.policy_revision='1';await assert.rejects(client.save({...policy(),enabled:false}));assert.equal(client.canEdit,false);assert.equal(client.current,null);assert.equal(calls.some(row=>row.op==='quiet_hours_update'),false);
  let release,entered;const started=new Promise(resolve=>entered=resolve),late=fixture(()=>new Promise(resolve=>{release=resolve;entered();}));const read=late.client.refresh();await started;late.client.close();release(page());await assert.rejects(read);assert.equal(late.client.current,null);
});
test('A held original cannot settle after policy changes on the same connection',async()=>{
  const held=Promise.withResolvers(),started=Promise.withResolvers();let original;
  const {client,identity,calls}=fixture(request=>{
    if(request.op==='quiet_hours_update'){original=page('2',request.quiet_hours,request.operation);throw Error('lost');}
    if(request.op==='quiet_hours_original'){started.resolve();return held.promise;}
    return original?page('2',original.quiet_hours):page();
  },'Admin');
  await client.refresh();await assert.rejects(client.save({...policy(),enabled:false}));
  const lookup=client.original();await started.promise;identity.policy_revision='1';held.resolve(original);
  await assert.rejects(lookup,{message:T.unavailable});assert.ok(client.pending);
  await client.original();assert.equal(client.pending,null);
  assert.equal(calls.filter(request=>request.op==='quiet_hours_update').length,1);
});
test('An overtaken Quiet Hours refresh cannot adopt older data',async()=>{
  const held=Promise.withResolvers(),started=Promise.withResolvers();let reads=0;
  const {client}=fixture(()=>{if(++reads===1){started.resolve();return held.promise;}return page('2');});
  const older=client.refresh();await started.promise;
  await client.refresh();held.resolve(page());
  await assert.rejects(older,{message:T.unavailable});assert.equal(client.current.revision,'2');
});
test('Concurrent confirmations of one Quiet Hours review send exactly one mutation',async()=>{
  const started=Promise.withResolvers(),reply=Promise.withResolvers();let request;
  const {client,calls}=fixture(value=>{
    if(value.op==='quiet_hours_update'){request=value;started.resolve();return reply.promise;}
    return request?page('2',request.quiet_hours):page();
  });
  await client.refresh();
  const draft={...policy(),enabled:false},first=client.save(draft),second=client.save(draft);
  const refused=assert.rejects(second,{message:T.unavailable});await started.promise;
  await refused;reply.resolve(page('2',request.quiet_hours,request.operation));await first;
  assert.equal(calls.filter(value=>value.op==='quiet_hours_update').length,1);
});
test('Blocked schedules require explicit review; User/Owner cannot approve themselves',async()=>{
  const definition={target_id:group,local:'2027-01-03T22:00',repeat:'daily',message:{bits:[[1]]},options:{}};
  for(const role of ['User','Owner']){const {client}=fixture(undefined,role);await assert.rejects(reviewScheduleQuietHours(client,definition,{valid(){},review(){assert.fail('No approval for this role');}}),{message:T.conflict});}
  const {client}=fixture();let reviews=0;assert.equal(await reviewScheduleQuietHours(client,definition,{valid(){},review:async captured=>{reviews++;assert.deepEqual(captured,definition);return false;}}),null);assert.equal(reviews,1);
  assert.equal(await reviewScheduleQuietHours(client,definition,{valid(){},review:async()=>true}),true);
  assert.equal(await reviewScheduleQuietHours(client,definition,{approvedDefinition:definition,valid(){},review(){assert.fail('Unchanged execution retains approval');}}),false);
});
test('Changed shared policy during a popup withdraws approval without schedule dispatch',async()=>{
  let revision='1';const {client,calls}=fixture(()=>page(revision));await assert.rejects(reviewScheduleQuietHours(client,{target_id:group,local:'2027-01-03T22:00',repeat:'once',message:{},options:{}},{valid(){},review:async()=>{revision='2';return true;}}));assert.equal(calls.some(row=>row.op==='schedule_change'),false);
});
