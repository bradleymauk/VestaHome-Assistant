import test from 'node:test';
import assert from 'node:assert/strict';
import {TemplateClient,MixedRecoveryClient,mixedRecoveryArguments} from '../../custom_components/vestahome/frontend/template-client.js';

const id='00000000-0000-4000-8000-000000000001',other='00000000-0000-4000-8000-000000000002';
const args=()=>({command:'restore',board_ids:[id],generation:'7',store_id:other,template_generation:'2',template_ids:['warm-welcome'],confirm:false,product:'Flagship'});
const token=()=>({collection_id:other,sequence:'9',nonce:id});
const committed=()=>({status:'committed',generation:'8',references:[],affected:'2'});
function fixture(respond){
  const calls=[],hass={connection:{},callWS:async command=>{const value=JSON.parse(command.payload);calls.push(value);return {payload:JSON.stringify(await respond(value))};}};
  const transport=new TemplateClient(()=>hass,new Set(['Blank'])),client=new MixedRecoveryClient(transport);return {client,calls,hass};
}

test('Mixed request admission is exact, bounded and frozen before preparation',async()=>{
  const value=args(),frozen=mixedRecoveryArguments(value);value.board_ids.push(other);assert.deepEqual(frozen.board_ids,[id]);assert.ok(Object.isFrozen(frozen.template_ids));
  for(const edit of [value=>value.generation=7,value=>value.generation='01',value=>value.generation=String(2n**63n-1n),value=>value.confirm=0,value=>value.confirm=true,value=>value.command='delete',value=>value.board_ids=[],value=>value.board_ids=[id,id],value=>value.board_ids=[id,...Array.from({length:63},(_,i)=>`${String(i+1).padStart(8,'0')}-0000-4000-8000-000000000001`)],value=>value.template_ids=['unknown'],value=>value.template_ids=['warm-welcome','warm-welcome'],value=>value.template_ids=[],value=>value.source='private']){const bad=args();edit(bad);assert.throws(()=>mixedRecoveryArguments(bad));}
  const {client,calls}=fixture(request=>request.op==='mixed_prepare'?token():committed());const input={...args(),product:'Note'};const operation=client.mutate(input);input.board_ids[0]=other;input.product='Flagship';await operation;assert.deepEqual(calls[1].arguments.board_ids,[id]);assert.equal(calls[1].arguments.product,'Note');assert.equal(client.unresolved,false);
});

test('Lost execute reply retains the original token; reconciliation never starts a new action',async()=>{
  let lost=true;const {client,calls}=fixture(request=>{if(request.op==='mixed_prepare')return token();if(request.op==='mixed_reconcile')return committed();if(lost)throw new Error('Synthetic lost reply');return committed();});
  await assert.rejects(client.mutate(args()));assert.equal(client.pending.phase,'unknown');await assert.rejects(client.mutate(args()));await assert.rejects(client.retryOriginal());assert.equal(calls.length,2);
  lost=false;assert.deepEqual(await client.reconcile(),committed());assert.deepEqual(calls.map(request=>request.op),['mixed_prepare','mixed_execute','mixed_reconcile']);assert.deepEqual(calls[2].token,calls[1].token);assert.deepEqual(calls[2].arguments,calls[1].arguments);
});

test('A pending original receipt permits only an explicit retry with identical descriptor and token',async()=>{
  let first=true;const {client,calls}=fixture(request=>{if(request.op==='mixed_prepare')return token();if(request.op==='mixed_reconcile')return {status:'pending'};if(first){first=false;throw new Error('Synthetic loss');}return committed();});
  await assert.rejects(client.mutate(args()));await client.reconcile();assert.equal(client.pending.phase,'prepared');await client.retryOriginal();assert.deepEqual(calls[1],calls[3]);assert.equal(calls.filter(request=>request.op==='mixed_prepare').length,1);
});

test('Malformed or lost prepare never executes a mutation and never invents a token',async()=>{
  for(const response of [()=>({sequence:'9'}),()=>({...token(),sequence:9}),()=>({...token(),extra:'private'}),()=>{throw new Error('Synthetic loss');}]){
    const {client,calls}=fixture(response);await assert.rejects(client.mutate(args()));assert.equal(client.pending,null);assert.deepEqual(calls.map(request=>request.op),['mixed_prepare']);
  }
});

test('Partial, unrelated, numeric or wrong-count outcomes remain unresolved',async()=>{
  for(const response of [{status:'pending'},{...committed(),affected:'1'},{...committed(),generation:'9'},{...committed(),generation:8},{...committed(),references:[{id,revision:'1'}]},{...committed(),extra:'private'}]){
    const {client}=fixture(request=>request.op==='mixed_prepare'?token():response);await assert.rejects(client.mutate(args()));assert.equal(client.pending.phase,'unknown');assert.equal(client.unresolved,true);
  }
});

test('Definite rollback clears pending; unavailable, expired and mismatched receipts never auto-replay',async()=>{
  for(const code of ['stale_generation','stale_templates','invalid_deleted_selection','template_store_changed','mixed_recovery_unavailable','operation_expired','operation_mismatch','library_busy']){
    const {client,calls}=fixture(request=>{if(request.op==='mixed_prepare')return token();throw Object.assign(new Error('constant'),{code});});await assert.rejects(client.mutate(args()),{code});assert.equal(client.unresolved,['mixed_recovery_unavailable','operation_expired','operation_mismatch','library_busy'].includes(code));assert.equal(calls.length,2);
  }
});

test('Connection replacement cannot admit a late outcome and preserves reconciliation ownership',async()=>{
  let release;const {client,hass}=fixture(request=>request.op==='mixed_prepare'?token():new Promise(resolve=>{release=resolve;}));const operation=client.mutate(args());await Promise.resolve();await Promise.resolve();await Promise.resolve();assert.ok(release);hass.connection={};release(committed());await assert.rejects(operation,{code:'library_session_changed'});assert.equal(client.pending.phase,'unknown');
});

test('A busy mixed client refuses a second preparation without queueing',async()=>{
  let release;const {client,calls}=fixture(request=>request.op==='mixed_prepare'?new Promise(resolve=>{release=resolve;}):committed());const operation=client.mutate(args());await assert.rejects(client.mutate(args()));assert.equal(calls.length,1);release(token());await operation;
});

test('Permanent deletion requires exact confirmation in the original frozen descriptor',async()=>{
  const {client,calls}=fixture(request=>request.op==='mixed_prepare'?token():committed());await client.mutate({...args(),command:'purge',confirm:true});assert.equal(calls[1].arguments.command,'purge');assert.equal(calls[1].arguments.confirm,true);assert.ok(Object.isFrozen(client.pending.arguments));
});
