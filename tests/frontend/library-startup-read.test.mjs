import test from 'node:test';
import assert from 'node:assert/strict';
import {waitForLibraryStartup} from '../../custom_components/vestahome/frontend/library-startup-read.js';

const clock={set:(fn,ms)=>ms===5000?{}:queueMicrotask(fn),clear(){}};
test('Quiet Hours waits only for read-only startup status before a fresh protected read',async()=>{
  const states=['starting','starting','ready'],calls=[];
  await waitForLibraryStartup({callWS:async request=>{calls.push(request);return {state:states.shift()};}},()=>true,null,clock);
  assert.equal(calls.length,3);assert.ok(calls.every(call=>call.type==='vestahome/library'&&call.action==='status'));
});
test('Failed stores, denied status and retired startup reads are never retried',async()=>{
  for(const mode of ['failed','unauthorized','retired']){
    let count=0;const hass={callWS:async()=>{count++;if(mode==='unauthorized')throw {code:'unauthorized'};return {state:'failed'};}};
    await assert.rejects(waitForLibraryStartup(hass,()=>mode!=='retired',null,clock));assert.equal(count,mode==='retired'?0:1);
  }
});
test('Closing during a held startup status cancels its wait without a later policy read',async()=>{
  const abort=new AbortController();let complete;
  const pending=waitForLibraryStartup({callWS:()=>new Promise(resolve=>complete=resolve)},()=>true,abort.signal,clock);
  abort.abort();await assert.rejects(pending);complete({state:'ready'});
});
