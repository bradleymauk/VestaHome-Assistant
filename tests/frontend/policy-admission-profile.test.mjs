import test from 'node:test';
import assert from 'node:assert/strict';
import {profilePolicy} from '../../tools/policy_admission_probe.mjs';

test('Policy stages retain required fences and omit redundant fenced Execute policy reads',async()=>{
  const r=await profilePolicy(200);
  assert.equal(r.writes,4);assert.equal(r.admittedPolicyReads,13);
  for(const stage of ['validation-policy','write-policy','settlement-policy','bulk-validation','bulk-settlement'])assert.equal(r.phases[stage].count,4);
  assert.equal(r.phases['execute-policy'],undefined);
  assert.equal(r.phases['policy-total'].count,1);
});
test('Diagnostics remain inert by default with identical admitted requests',async()=>{
  const off=await profilePolicy(64,'warm',false),on=await profilePolicy(64);
  assert.deepEqual(off.phases,{});assert.equal(off.admittedPolicyReads,on.admittedPolicyReads);assert.equal(off.writes,on.writes);
});
test('Admission and read retry are measured separately and never replay writes',async()=>{
  const admission=await profilePolicy(64,'admission'),retry=await profilePolicy(64,'busy-retry');
  assert.ok(admission.phases['read-admission'].count>0);assert.ok(retry.phases['read-backoff'].count>0);
  assert.equal(admission.writes,1);assert.equal(retry.writes,1);
});
