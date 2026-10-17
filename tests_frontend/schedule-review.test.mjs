import test from 'node:test';
import assert from 'node:assert/strict';
import { schedulerClock,validateScheduleFields,ScheduleReviewStore,scheduleTransitionDetails } from '../custom_components/vestahome/frontend/schedule-review.js';
import { TRANSITIONS } from '../custom_components/vestahome/frontend/editor.js';

const now=new Date('2026-10-16T12:00:00Z'),zone='America/New_York';
const boards=[{entry_id:'demo-a'},{entry_id:'demo-b'}],values=new Set(['Blank','Red']);
const fields=()=>({entry_id:'demo-a',local_datetime:'2026-10-17T09:30',recurrence:'Once'});
const capture=()=>({message:{version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))},transition:{}});

test('schedule transition summary uses picker display names, shared labels and explicit delay units',()=>{
  for(const choice of TRANSITIONS)assert.equal(scheduleTransitionDetails({strategy:choice.value})[0],`Transition: ${choice.name}`);
  assert.deepEqual(scheduleTransitionDetails({strategy:'reverse-column',step_size:1,step_interval_ms:15}),['Transition: Drift','Step size: 1','Step delay (ms): 15 ms']);
  assert.deepEqual(scheduleTransitionDetails({}),['Transition: Classic','Device default']);
  assert.equal(scheduleTransitionDetails({strategy:'column',step_interval_ms:0})[2],'Step delay (ms): Device default');
  assert.throws(()=>scheduleTransitionDetails({strategy:'unknown'}));
});

test('schedule UX validates calendar, future wall time, recurrence and target without claiming DST resolution',()=>{
  assert.equal(schedulerClock(now,zone),'2026-10-16T08:00');
  assert.equal(validateScheduleFields(fields(),boards,zone,now).time_zone,zone);
  for(const local_datetime of ['', '2026-02-30T12:00','2026-10-17T25:00','2026-10-16T08:00','0000-01-01T12:00'])assert.throws(()=>validateScheduleFields({...fields(),local_datetime},boards,zone,now));
  assert.throws(()=>validateScheduleFields({...fields(),recurrence:'Hourly'},boards,zone,now));
  assert.throws(()=>validateScheduleFields({...fields(),entry_id:'missing'},boards,zone,now));
  for(const recurrence of ['Once','Daily','Weekly'])assert.equal(validateScheduleFields({...fields(),recurrence},boards,zone,now).recurrence,recurrence);
});

test('temporary schedule snapshots are immutable and edits retain captured content and transition',()=>{
  const model=new ScheduleReviewStore(),source=capture();source.transition={strategy:'RowByRow',step_size:2};
  const first=model.save(fields(),source,boards,zone,values,now);source.message.bits[0][0]='Red';source.transition.step_size=3;
  assert.equal(first.message.bits[0][0],'Blank');assert.equal(first.transition.step_size,2);
  assert.throws(()=>{first.message.bits[0][0]='Red';},TypeError);
  const edited=model.save({...fields(),recurrence:'Weekly'},source,boards,zone,values,now,{id:first.id,revision:first.revision});
  assert.equal(edited.id,first.id);assert.equal(edited.revision,2);assert.deepEqual(edited.message,first.message);assert.deepEqual(edited.transition,first.transition);
});

test('duplicate or stale temporary schedule actions never replace or resurrect another draft',()=>{
  const model=new ScheduleReviewStore(),first=model.save(fields(),capture(),boards,zone,values,now);
  assert.throws(()=>model.save(fields(),capture(),boards,zone,values,now),/already uses/);
  const second=model.save({...fields(),entry_id:'demo-b'},capture(),boards,zone,values,now);
  assert.throws(()=>model.save({...fields(),recurrence:'Daily'},capture(),boards,zone,values,now,{id:first.id,revision:0}),/changed/);
  model.remove(first.id,first.revision);assert.throws(()=>model.remove(first.id,first.revision),/changed/);
  assert.deepEqual(model.list(),[second]);
  assert.throws(()=>model.save(fields(),{message:{bits:[]},transition:{}},boards,zone,values,now));assert.deepEqual(model.list(),[second]);
});
