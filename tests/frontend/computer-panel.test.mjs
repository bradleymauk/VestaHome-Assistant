import test from 'node:test';
import assert from 'node:assert/strict';
import {ComputerPanel} from '../../custom_components/vestahome/frontend/computer-panel.js';
import {CONNECTED_COMPUTER_TEXT as T} from '../../custom_components/vestahome/frontend/connected-computer-text.js';

test('Computer management reads only the current protocol and cannot send retired permission mutations',async()=>{
  const panel=Object.create(ComputerPanel.prototype),calls=[],adopted=[],error={textContent:''};
  Object.assign(panel,{epoch:0,busy:false,gateway:{active:()=>true},workspace:{hass:{connection:{},callWS:async command=>{calls.push(command);return {version:2,result:{revision:'1'}};}}},roles:{busy:false,adopt:value=>adopted.push(value)},q:()=>error,page(){},lock(){}});
  await panel.run('save',{auto_approve:true,computers:[]});assert.equal(calls.length,0);
  await panel.run();assert.deepEqual(calls,[{type:'vestahome/computers',action:'status'}]);assert.equal(adopted.length,1);assert.equal(panel.loadFailed,false);
});

test('A rejected obsolete response clears old private rows and shows unavailable without a legacy fallback',async()=>{
  const panel=Object.create(ComputerPanel.prototype),error={textContent:''};let cleared=0;
  Object.assign(panel,{epoch:0,busy:false,gateway:{active:()=>true},workspace:{hass:{connection:{},callWS:async()=>({revision:'1',computers:[]})}},roles:{busy:false,state:{private:'old'},host:{replaceChildren(){cleared++;}},adopt:()=>assert.fail('Obsolete data cannot be adopted.')},q:()=>error,page(){},lock(){}});
  await panel.run();assert.equal(panel.roles.state,null);assert.equal(cleared,1);assert.equal(error.textContent,T.unavailable);assert.equal(panel.loadFailed,true);
});
