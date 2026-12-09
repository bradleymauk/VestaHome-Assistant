import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryRecovery} from '../../custom_components/vestahome/frontend/library-recovery.js';

test('Recovery retirement clears private UI captures while retaining the exact original',()=>{
  const original={descriptor:{command:'purge',arguments:{identity:'private-id'}}},client={pending:original};
  const owner=new LibraryRecovery({client});
  for(const field of ['bulkCapture','purgeMode','purgeTarget','confirmGeneration','deletedActionCapture'])owner[field]={name:'Private name'};
  owner.retire();owner.retire();
  for(const field of ['bulkCapture','purgeMode','purgeTarget','confirmGeneration','deletedActionCapture'])assert.equal(owner[field],null);
  assert.equal(client.pending,original);
});

test('Actual panel retires repeated confirmation captures without abandoning pending outcomes',()=>{
  const panel=Object.create(LibraryPanel.prototype),origin={},purge={},pending={descriptor:{command:'purge'}};
  Object.assign(panel,{purge,client:{pending},library:{open:true,querySelector:()=>origin},epoch:1});
  for(let cycle=0;cycle<500;cycle++){
    panel.purgeTarget={id:'private-id',name:'Private name'};panel.deletedActionCapture={name:'Private name'};panel.bulkCapture={entries:[{name:'Private name'}]};
    assert.equal(panel.retireLibraryDialog(purge),origin);
    assert.equal(panel.purgeTarget,null);assert.equal(panel.deletedActionCapture,null);assert.equal(panel.bulkCapture,null);
    assert.equal(panel.client.pending,pending);
  }
});
