import test from 'node:test';
import assert from 'node:assert/strict';
import {friendlyDateTime,friendlyScheduleTime} from '../../custom_components/vestahome/frontend/date-display.js';
const now=new Date('2026-11-09T00:30:00Z');

test('Friendly instant dates use full month names and retain the explicit display time zone',()=>{
  assert.match(friendlyDateTime('2026-10-22T12:51:00Z','en-US','UTC',now),/^October 22, 2026.*12:51 PM$/);
  assert.match(friendlyDateTime('2026-10-22T12:51:00Z','en-GB','UTC',now),/^22 October 2026.*12:51$/);
  assert.throws(()=>friendlyDateTime('not a timestamp'),RangeError);
});

test('Schedule dates preserve their authored wall time rather than interpreting it in the browser zone',()=>{
  assert.match(friendlyScheduleTime('2026-10-22T12:51','en-US','UTC',now),/^October 22, 2026.*12:51 PM$/);
  assert.match(friendlyScheduleTime('2026-10-22T00:05','en-US','UTC',now),/^October 22, 2026.*12:05 AM$/);
});

test('Recent dates compare calendar days in the display or schedule time zone',()=>{
  assert.equal(friendlyDateTime('2026-11-08T23:30:00Z','en-US','America/New_York',now),'Today, 6:30 PM');
  assert.equal(friendlyDateTime('2026-11-08T23:30:00Z','en-US','UTC',now),'Yesterday, 11:30 PM');
  assert.equal(friendlyScheduleTime('2026-11-09T00:05','en-US','America/New_York',now),'Tomorrow, 12:05 AM');
  assert.equal(friendlyScheduleTime('2026-11-06T12:51','en-US','America/New_York',now),'2 days ago, 12:51 PM');
});

test('Schedule display retains authored times around clock changes',()=>{
  assert.match(friendlyScheduleTime('2026-11-01T01:30','en-US'),/1:30 AM$/);
  assert.match(friendlyScheduleTime('2026-03-08T03:00','en-GB'),/3:00$/);
});
