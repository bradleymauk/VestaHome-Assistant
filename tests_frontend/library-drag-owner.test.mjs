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

test('Escape retires the drag owner as well as its visual so a later drop cannot commit',()=>{
  const handlers=new Map(),marked={dataset:{dropPosition:'move'}},library={addEventListener:(name,handler)=>handlers.set(name,handler),querySelectorAll:()=>[marked]};
  const owner=new LibraryDrag({library});owner.install();owner.source={kind:'item'};let previews=0,prevented=0;owner.preview=()=>previews++;
  handlers.get('keydown')({key:'Escape',preventDefault:()=>prevented++});
  assert.equal(owner.source,null);assert.equal(owner.preview,null);assert.equal(marked.dataset.dropPosition,undefined);assert.equal(previews,1);assert.equal(prevented,1);
  handlers.get('drop')({target:{closest:()=>null}});assert.equal(previews,1);
});

test('A horizontal category rail chooses insertion by X rather than the desktop Y axis',()=>{
  const handlers=new Map(),library={open:true,addEventListener:(name,handler)=>handlers.set(name,handler),querySelectorAll:()=>[]};
  const rail={ownerDocument:{defaultView:{getComputedStyle:()=>({display:'flex'})}}},target={dataset:{categoryId:'b'},closest:selector=>selector==='[data-category-rail]'?rail:target,getBoundingClientRect:()=>({x:0,y:0,width:100,height:40}),hasAttribute:name=>name==='data-category-id'};
  const owner=new LibraryDrag({library,workspace:{isConnected:true},client:{unresolved:false},view:'graphics',epoch:1,librarySession:1,savedId:'saved'});owner.install();owner.source={kind:'category',id:'a',epoch:1,session:1,view:'graphics'};
  const event={target,dataTransfer:{types:['application/x-vestahome-library']},clientY:1,clientX:90,preventDefault(){}};handlers.get('dragover')(event);assert.equal(target.dataset.dropPosition,'after');
  event.clientX=10;event.clientY=39;handlers.get('dragover')(event);assert.equal(target.dataset.dropPosition,'before');
});

test('Category target outline clears on row exit inside Library, retains child hover, and rejects its source category',()=>{
  const handlers=new Map(),child={},outside={},target={dataset:{categoryId:'other',dropPosition:'move'},contains:node=>node===child,closest(){return this;},hasAttribute:name=>name==='data-category-id',getBoundingClientRect:()=>({x:0,y:0,width:100,height:40})};
  const library={open:true,contains:()=>true,addEventListener:(name,fn)=>handlers.set(name,fn),querySelectorAll:()=>[target]};
  const owner=new LibraryDrag({library,workspace:{isConnected:true},client:{unresolved:false},view:'saved',epoch:1,librarySession:1});owner.install();owner.source={kind:'item',category_id:'source',epoch:1,session:1,view:'saved'};
  handlers.get('dragleave')({target,relatedTarget:child});assert.equal(target.dataset.dropPosition,'move');
  handlers.get('dragleave')({target,relatedTarget:outside});assert.equal(target.dataset.dropPosition,undefined);
  const event={target,dataTransfer:{types:['application/x-vestahome-library']},preventDefault(){this.accepted=true;}};
  handlers.get('dragover')(event);assert.equal(target.dataset.dropPosition,'move');assert.equal(event.dataTransfer.dropEffect,'move');
  target.dataset.categoryId='source';event.accepted=false;handlers.get('dragover')(event);
  assert.equal(target.dataset.dropPosition,undefined);assert.equal(event.dataTransfer.dropEffect,'none');assert.equal(event.accepted,false);
});
