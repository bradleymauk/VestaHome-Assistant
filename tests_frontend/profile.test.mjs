import test from 'node:test';
import assert from 'node:assert/strict';
import {ProfilePanel,validName,PROFILE_TEXT} from '../custom_components/vestahome/frontend/profile-panel.js';

function fixture(callWS){
  const value=Object.create(ProfilePanel.prototype),error={textContent:''};
  Object.assign(value,{generation:1,busy:false,name:'Alex',panel:{workspace:{_hass:{callWS}}},q:()=>error,render(){this.rendered=this.name;}});
  return {value,error};
}
test('Name validation trims but rejects blank, overlong and control characters',()=>{
  assert.equal(validName('  Alex  '),true);
  for(const value of ['',null,'a'.repeat(101),'Bad\nName','Bad\x7fName'])assert.equal(validName(value),false);
});
test('Inline save commits server name and closes first-run prompt only after success',async()=>{
  const calls=[],{value}=fixture(async command=>{calls.push(command);return {name:'Sam'};});let closed=0;
  value.dialog={querySelector:()=>({textContent:''}),close(){closed++;}};
  await value.save(' Sam ');assert.equal(value.name,'Sam');assert.equal(closed,1);assert.equal(value.rendered,'Sam');
  assert.deepEqual(calls,[{type:'vestahome/profile',action:'save',name:'Sam'}]);
});
test('Failed save preserves committed name and redacts server details',async()=>{
  const {value,error}=fixture(async()=>{throw Error('private');});await value.save('Sam');assert.equal(value.name,'Alex');assert.equal(error.textContent,PROFILE_TEXT.error);assert.equal(value.busy,false);
});
test('Disconnect invalidates a late name save',async()=>{
  let resolve;const {value}=fixture(()=>new Promise(done=>{resolve=done;}));const pending=value.save('Sam');value.disconnect();resolve({name:'Sam'});await pending;assert.equal(value.name,'Alex');assert.equal(value.rendered,undefined);
});
test('Missing profile opens prompt; saved profile does not',async()=>{
  const {value}=fixture(async()=>({name:''}));let prompts=0;value.prompt=()=>prompts++;await value.load();assert.equal(prompts,1);value.panel.workspace._hass.callWS=async()=>({name:'Alex'});await value.load();assert.equal(prompts,1);assert.equal(value.name,'Alex');
});
test('Startup reads retry a busy owner without replaying a save',async()=>{
  let reads=0;const {value}=fixture(async command=>{assert.equal(command.action,'read');if(++reads===1)throw {code:'profile_busy'};return {name:'Alex'};});await value.load();assert.equal(reads,2);assert.equal(value.name,'Alex');
});
