import test from 'node:test';
import assert from 'node:assert/strict';
import {bulkBoardFixture} from './library-bulk-fixture.mjs';
import {withRecordDom} from './record-test-dom.mjs';
import {LibraryBulkDiagnostic,bulkDiagnosticEnabled} from '../../custom_components/vestahome/frontend/library-bulk-diagnostic.js';

async function fixture(action,{admin=true,mixed=false,enabled=true}={}){
  const old=Object.getOwnPropertyDescriptor(globalThis,'location');
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:enabled?'?vestahome_timing=1&vestahome_bulk_diagnostic=1':''}});
  try{return await withRecordDom(async()=>{
    const f=await bulkBoardFixture(200);f.client.hass.user={is_admin:admin};
    for(const row of f.capture.entries)row.name='Perf Codex Public Board';if(mixed)f.capture.entries[0].name='User board';
    const panel={client:f.client,library:f.api.library,get bulkSequence(){return f.api.bulkSequence;}},diagnostic=new LibraryBulkDiagnostic(panel);
    await action(f,panel,diagnostic);
  });}finally{if(old)Object.defineProperty(globalThis,'location',old);else delete globalThis.location;}
}

test('Opt-in admin diagnostic discards only the second committed test reply and recovery never continues',()=>fixture(async(f,panel,diagnostic)=>{
  assert.equal(bulkDiagnosticEnabled(panel),true);diagnostic.arm.click();
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}),{code:'library_unavailable'});
  assert.equal(f.state.executes,2);assert.equal(diagnostic.armed,false);assert.equal(f.client.pending.phase,'unknown');
  const result=await f.client.reconcile();await f.recovery.confirmRecovered(f.api.library,result,()=>{});
  assert.equal(f.state.executes,2);assert.equal(f.visible.size,73);
}));

for(const options of [{admin:false},{enabled:false},{mixed:true}])test(`Diagnostic cannot discard without admin, explicit activation and an all-test selection ${JSON.stringify(options)}`,()=>fixture(async(f,_panel,diagnostic)=>{
  diagnostic.arm.click();await f.recovery.executeOwnedBulk(f.capture,()=>{});assert.equal(f.state.executes,4);assert.equal(f.visible.size,1);assert.equal(f.client.unresolved,false);
},options));

test('Reload diagnostics use explicit closed reasons and never claim every page is a full refresh',()=>fixture(async(_f,_panel,diagnostic)=>{
  const debug=console.debug,rows=[];console.debug=(...row)=>rows.push(row);
  try{for(const reason of ['page','initial','navigation','manual','background','mutation-fallback','receipt-recovery','PRIVATE'])diagnostic.refresh(reason);}
  finally{console.debug=debug;}
  assert.deepEqual(rows.map(row=>row.slice(1)),['page','initial','navigation','manual','background','mutation-fallback','receipt-recovery','unspecified'].map(reason=>['reload',reason]));
  assert.ok(!JSON.stringify(rows).includes('PRIVATE'));assert.ok(!JSON.stringify(rows).includes('full-refresh'));
}));
for(const options of [{admin:false},{enabled:false}])test(`Reload reasons stay silent without activation ${JSON.stringify(options)}`,()=>fixture(async(_f,_panel,diagnostic)=>{
  const debug=console.debug,rows=[];console.debug=(...row)=>rows.push(row);try{diagnostic.refresh('receipt-recovery');}finally{console.debug=debug;}
  assert.deepEqual(rows,[]);
},options));

test('Lost-reply settlement carries a receipt-recovery cause without continuing writes',async()=>{
  const f=await bulkBoardFixture(200,{action:'restore',dropAt:2}),causes=[];
  const settle=f.api.finishBulkRecovery;
  f.api.finishBulkRecovery=async function(...args){causes.push(args[3]);return settle.apply(this,args);};
  await assert.rejects(f.recovery.executeOwnedBulk(f.capture,()=>{}));
  assert.deepEqual(causes,[false]);
  const result=await f.client.reconcile();await f.recovery.confirmRecovered(f.api.library,result,()=>{});
  assert.deepEqual(causes,[false,true]);assert.equal(f.state.executes,2);
});
