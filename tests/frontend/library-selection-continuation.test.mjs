import test from 'node:test';
import assert from 'node:assert/strict';
import {LibrarySelectionContinuation} from '../../custom_components/vestahome/frontend/library-selection-continuation.js';

test('Reentrant notification may admit a new selection without resuming the retired one',()=>{
  const state={connected:true,open:true,epoch:1,session:2,view:'saved',generation:'9'},row={isConnected:true};let replacement;
  const owner=new LibrarySelectionContinuation({state:()=>state,changed:()=>{replacement=owner.begin('item',row);}});
  const first=owner.begin('item',row);first.pendingEdit=true;
  assert.equal(owner.complete('item',first,true),false);assert.equal(owner.item,replacement);
});

test('Selection completion retires only its exact ticket and changed authority cannot resume a double-click',()=>{
  for(const kind of ['category','item'])for(const mode of ['good','epoch','session','view','generation','connected','open','row','failed','replaced','cancelled']){
    const state={connected:true,open:true,epoch:1,session:2,view:'saved',generation:'9'},row={isConnected:true};let changes=0;
    const owner=new LibrarySelectionContinuation({state:()=>state,changed:()=>changes++}),ticket=owner.begin(kind,row);
    ticket.pendingEdit=true;
    if(['epoch','session','view','generation'].includes(mode))state[mode]='changed';
    if(['connected','open'].includes(mode))state[mode]=false;
    if(mode==='row')row.isConnected=false;
    const replacement=mode==='replaced'?owner.begin(kind,row):null;
    if(mode==='cancelled')owner[kind]=null;
    assert.equal(owner.complete(kind,ticket,mode!=='failed'),mode==='good',kind+':'+mode);
    assert.equal(owner[kind],replacement);assert.equal(changes,['replaced','cancelled'].includes(mode)?0:1);
  }
});
