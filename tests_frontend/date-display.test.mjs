import test from 'node:test';
import assert from 'node:assert/strict';
import {friendlyDateTime,friendlyScheduleTime} from '../custom_components/vestahome/frontend/date-display.js';

test('Friendly instant dates use full month names and retain the explicit display time zone',()=>{
  assert.match(friendlyDateTime('2026-10-22T12:51:00Z','en-US','UTC'),/^October 22, 2026.*12:51 PM$/);
  assert.match(friendlyDateTime('2026-10-22T12:51:00Z','en-GB','UTC'),/^22 October 2026.*12:51$/);
  assert.throws(()=>friendlyDateTime('not a timestamp'),RangeError);
});

test('Schedule dates preserve their authored wall time rather than interpreting it in the browser zone',()=>{
  assert.match(friendlyScheduleTime('2026-10-22T12:51','en-US'),/^October 22, 2026.*12:51 PM$/);
  assert.match(friendlyScheduleTime('2026-10-22T00:05','en-US'),/^October 22, 2026.*12:05 AM$/);
});
