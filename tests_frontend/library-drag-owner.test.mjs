import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryDrag} from '../custom_components/vestahome/frontend/library-drag.js';

test('Drag cleanup retires state before a failing preview callback and is repeatable',()=>{
  const marked={dataset:{dropPosition:'after'}},owner=new LibraryDrag({library:{querySelectorAll:()=>[marked]}});
  owner.source={id:'private'};let calls=0;owner.preview=()=>{calls++;assert.equal(owner.source,null);throw Error('synthetic cleanup');};
  assert.throws(()=>owner.clearDrag(),/synthetic cleanup/);owner.clearDrag();
  assert.equal(calls,1);assert.equal(owner.preview,null);assert.equal(marked.dataset.dropPosition,undefined);
});

test('One installed drag surface rejects late drops after close, disconnect, epoch or session replacement',()=>{
  for(const mode of ['close','disconnect','epoch','session']){
    const handlers=new Map(),library={open:true,addEventListener:(name,fn)=>{assert.equal(handlers.has(name),false);handlers.set(name,fn);},querySelectorAll:()=>[]};
    const target={closest(){return this;},getBoundingClientRect:()=>({x:0,y:0,width:10,height:10}),hasAttribute:()=>true};
    const api={library,workspace:{isConnected:true},client:{unresolved:false},view:'graphics',epoch:1,librarySession:1,openNewCategory:()=>assert.fail('Stale drop'),applyDrop:()=>assert.fail('Stale drop')};
    const owner=new LibraryDrag(api);owner.install();owner.install();owner.source={kind:'item',epoch:1,session:1,view:'graphics'};
    if(mode==='close')library.open=false;if(mode==='disconnect')api.workspace.isConnected=false;if(mode==='epoch')api.epoch++;if(mode==='session')api.librarySession++;
    handlers.get('drop')({target,dataTransfer:{types:['application/x-vestahome-library']},preventDefault:()=>assert.fail('Stale drop')});
    assert.equal(owner.source,null);
  }
});
