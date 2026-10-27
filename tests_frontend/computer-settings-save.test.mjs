import test from 'node:test';
import assert from 'node:assert/strict';
import {ComputerPanel} from '../custom_components/vestahome/frontend/computer-panel.js';

test('One computer-settings save captures changed approved computers and auto-approval together',async()=>{
  const panel=Object.create(ComputerPanel.prototype),calls=[];
  panel.state={auto_approve:false,computers:[
    {client:'one',approved:true,publishing:true,scheduling:true},
    {client:'two',approved:true,publishing:true,scheduling:true},
    {client:'revoked',approved:false,publishing:false,scheduling:false}
  ]};
  const rows=[['one',false,true],['two',true,false]].map(([client,publishing,scheduling])=>({dataset:{client},querySelector(selector){return {checked:selector.includes('publishing')?publishing:scheduling};}}));
  panel.q=selector=>selector==='[data-computer-auto]'?{checked:true}:{children:rows};
  panel.saveButton={disabled:false};panel.busy=false;panel.run=async(...args)=>calls.push(args);
  await panel.save();
  assert.deepEqual(calls,[['save',{auto_approve:true,computers:[{client:'one',publishing:false,scheduling:true},{client:'two',publishing:true,scheduling:false}]}]]);
  panel.saveButton.disabled=true;await panel.save();assert.equal(calls.length,1);
});
