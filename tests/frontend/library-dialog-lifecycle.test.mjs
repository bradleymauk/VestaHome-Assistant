import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryDialogLifecycle} from '../../custom_components/vestahome/frontend/library-dialog-lifecycle.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

// Modal lifecycle doubles; native browser focus/geometry remain separate proof.
function surface() {
  const input={value:'private draft'},close={},error={textContent:'old'},status={textContent:'old'};
  return {open:false,input,closeButton:close,error,status,
    querySelector:key=>key==='[data-close]'?close:key==='[data-error]'?error:status,
    querySelectorAll:()=>[input],showModal(){this.open=true;},close(){this.open=false;this.onclose?.();}};
}
function fixture() {
  const state={working:false,resetting:false,connected:true,hasConnection:true},target={isConnected:true,disabled:false,focus(){this.focuses++;},focuses:0};let retired=0;
  const owner=new LibraryDialogLifecycle({state:()=>state,retire:()=>{retired++;return target;}}),dialog=surface();
  return {owner,dialog,state,target,retired:()=>retired};
}

test('Busy modal blocks Cancel and Escape; settled close clears once and returns focus once',()=>{
  const {owner,dialog,state,target,retired}=fixture();owner.present(dialog);state.working=true;let prevented=false;
  dialog.closeButton.onclick();dialog.oncancel({preventDefault(){prevented=true;}});assert.equal(dialog.open,true);assert.equal(prevented,true);
  state.working=false;dialog.closeButton.onclick();dialog.onclose();assert.equal(dialog.input.value,'');assert.equal(dialog.error.textContent,'');
  assert.equal(dialog.status.textContent,'');assert.equal(retired(),1);assert.equal(target.focuses,1);
});

test('Late close cannot clear the reopened dialog or consume its current lifecycle',()=>{
  const {owner,dialog,target,retired}=fixture();owner.present(dialog);dialog.open=false;
  owner.present(dialog);dialog.input.value='new draft';dialog.onclose();assert.equal(dialog.input.value,'new draft');assert.equal(retired(),0);
  dialog.close();dialog.onclose();assert.equal(retired(),1);assert.equal(target.focuses,1);
});

test('Nested child cancellation preserves its parent draft and open state',()=>{
  const state={working:false,resetting:false,connected:true,hasConnection:true},parent=surface(),child=surface(),focus={calls:0,focus(){this.calls++;}};
  const owner=new LibraryDialogLifecycle({state:()=>state,retire:dialog=>dialog===child?focus:null});owner.present(parent);owner.present(child);
  child.close();assert.equal(parent.open,true);assert.equal(parent.input.value,'private draft');assert.equal(child.input.value,'');assert.equal(focus.calls,1);
});

test('Settled child close refreshes controls once after retirement and cannot focus a reentrant opening',()=>{
  for(const reopen of [false,true]){
    const dialog=surface(),events=[],target={focus:()=>events.push('focus')};let owner;
    owner=new LibraryDialogLifecycle({state:()=>({connected:true,hasConnection:true}),
      retire:()=>{events.push('retire');return target;},changed:()=>{events.push('controls');if(reopen)owner.present(dialog);}});
    owner.present(dialog);dialog.close();
    assert.deepEqual(events,reopen?['retire','controls']:['retire','controls','focus']);
    assert.equal(dialog.open,reopen);
  }
});

test('Reset disconnected missing-connection or detached origins cannot steal focus',()=>{
  for(const mode of ['resetting','connected','hasConnection','detached','suppressed']){
    const {owner,dialog,state,target,retired}=fixture();owner.present(dialog);
    if(mode==='resetting')state.resetting=true;if(['connected','hasConnection'].includes(mode))state[mode]=false;
    if(mode==='detached')target.isConnected=false;if(mode==='suppressed')dialog.suppressClose=true;
    dialog.close();assert.equal(target.focuses,0,mode);assert.equal(retired(),1);assert.equal(dialog.input.value,'');
  }
});

test('Presentation failure permits a fresh opening without retiring unshown state',()=>{
  const {owner,dialog,retired}=fixture();const present=dialog.showModal;dialog.showModal=()=>{throw new Error('synthetic show failure');};
  assert.throws(()=>owner.present(dialog),/synthetic show failure/);dialog.onclose();assert.equal(retired(),0);assert.equal(dialog.input.value,'private draft');
  dialog.showModal=present;owner.present(dialog);dialog.close();assert.equal(retired(),1);
});

test('Actual category retirement rebases only its retained inline draft and keeps pending originals',()=>{
  const panel=Object.create(LibraryPanel.prototype),dialog=surface(),selection={calls:0,focus(){this.calls++;}},editing={epoch:3,select:selection};
  Object.assign(panel,{categoryCreate:dialog,library:{open:true},inlineEditors:{saved:editing},categoryEditing:editing,epoch:3});
  const pending={synthetic:'original'},capture={synthetic:'parent draft'};panel.client={pending};panel.capture=capture;
  const owner=new LibraryDialogLifecycle({state:()=>({connected:true,hasConnection:true}),retire:surface=>panel.retireLibraryDialog(surface)});
  owner.present(dialog);dialog.close();dialog.onclose();assert.equal(editing.epoch,4);assert.equal(panel.epoch,4);assert.equal(selection.calls,1);
  assert.equal(panel.categoryEditing,null);assert.equal(panel.inlineSaved,editing);assert.equal(panel.client.pending,pending);assert.equal(panel.capture,capture);
});
