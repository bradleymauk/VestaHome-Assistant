import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';

function panel() {
  const value=Object.create(LibraryPanel.prototype);
  Object.assign(value,{library:{open:true},save:{open:false},edit:{},purge:{},undo:[],librarySession:1,undoOwner:1,client:{pending:{reserved:{nonce:'first'},descriptor:{command:'delete'}}}});
  return value;
}

test('Permanent Library retains only five undo references and deduplicates receipt replay',()=>{
  const value=panel();
  for(let index=0;index<6;index++){value.client.pending.reserved.nonce=String(index);value.recordResult('delete',{references:[{id:String(index),revision:'2'}]});}
  assert.deepEqual(value.undo.map(entry=>entry.id),['1','2','3','4','5']);
  value.recordResult('delete',{references:[{id:'5',revision:'2'}]});
  assert.equal(value.undo.length,5);
  assert.deepEqual(Object.keys(value.undo[0]),['id','revision']);
});

test('Reconciled deletion cannot recreate an undo stack from a closed or previous Library session',()=>{
  const value=panel();value.library.open=false;
  value.recordResult('delete',{references:[{id:'old',revision:'2'}]});assert.equal(value.undo.length,0);
  value.client.pending.reserved.nonce='second';value.library.open=true;value.librarySession=2;
  value.recordResult('delete',{references:[{id:'old',revision:'2'}]});assert.equal(value.undo.length,0);
  value.client.pending.reserved.nonce='third';value.undoOwner=2;
  value.recordResult('delete',{references:[{id:'current',revision:'2'}]});assert.equal(value.undo[0].id,'current');
});

test('Reconciled nested edit or purge refreshes the parent before closing, without another mutation',async()=>{
  for(const command of ['rename','move','purge']){
    const value=panel(),events=[],status={textContent:''};
    const dialog={open:true,querySelector:()=>status,close(){events.push('close');this.open=false;}};
    if(command==='purge')value.purge=dialog;else value.edit=dialog;
    value.client.pending.descriptor.command=command;
    value.items=async(cursor,valid)=>{assert.equal(cursor,null);valid();events.push('refresh');};
    await value.confirmRecovered(dialog,{status:'committed',references:[]},()=>events.push('valid'));
    assert.deepEqual(events,['valid','refresh','close']);
    assert.equal(status.textContent,'Original operation committed.');
    assert.equal(value.undo.length,0);
  }
});
