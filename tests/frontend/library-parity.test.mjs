import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

// Routing doubles only: these do not establish native focus or rendered parity.
function fixture() {
  const events=[],gallery={contains:target=>target.inGallery===true};
  const library={open:true,querySelector:()=>gallery};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{
    library,workspace:{isConnected:true},view:'boards',working:false,
    client:{unresolved:false},selected:{id:'selected'},undo:[{id:'deleted'}],
    changeItem:command=>events.push(command),undoDelete:()=>events.push('undo')
  });
  const target={inGallery:true,matches:()=>false,closest:()=>null};
  const event={key:'Delete',target,preventDefault(){this.defaultPrevented=true;}};
  return {value,event,target,events,gallery};
}

test('Delete is an unmodified Graphics-carousel action, never a category/footer or other-tab shortcut',()=>{
  for(const mode of ['gallery','outside','saved','deleted','ctrl','meta','shift','alt','composing','handled','working','unresolved','closed','detached','text','editable','modal']){
    const {value,event,target,events}=fixture();
    if(mode==='outside')target.inGallery=false;
    if(['saved','deleted'].includes(mode))value.view=mode;
    if(['ctrl','meta','shift','alt'].includes(mode))event[mode+'Key']=true;
    if(mode==='composing')event.isComposing=true;
    if(mode==='handled')event.defaultPrevented=true;
    if(mode==='working')value.working=true;
    if(mode==='unresolved')value.client.unresolved=true;
    if(mode==='closed')value.library.open=false;
    if(mode==='detached')value.workspace.isConnected=false;
    if(mode==='text')target.matches=()=>true;
    if(mode==='editable')target.closest=()=>({});
    if(mode==='modal')value.edit={open:true};
    value.handleLibraryKey(event);
    assert.deepEqual(events,mode==='gallery'?['delete']:[],mode);
    if(mode!=='handled')assert.equal(Boolean(event.defaultPrevented),mode==='gallery',mode);
  }
});

test('Gallery deletion undo leaves redo/Alt shortcuts, empty history and other tabs unconsumed',()=>{
  for(const mode of ['ctrl','meta','shift','alt','empty','saved','deleted','text','unresolved']){
    const {value,event,target,events}=fixture();event.key='z';event.ctrlKey=true;
    if(mode==='meta'){event.ctrlKey=false;event.metaKey=true;}
    if(mode==='shift')event.shiftKey=true;
    if(mode==='alt')event.altKey=true;
    if(mode==='empty')value.undo=[];
    if(['saved','deleted'].includes(mode))value.view=mode;
    if(mode==='text')target.matches=()=>true;
    if(mode==='unresolved')value.client.unresolved=true;
    value.handleLibraryKey(event);const accepted=['ctrl','meta'].includes(mode);
    assert.deepEqual(events,accepted?['undo']:[],mode);
    assert.equal(Boolean(event.defaultPrevented),accepted,mode);
  }
});

test('Enter saves an enabled name draft, not Cancel, a category picker, IME input or overwrite review',()=>{
  for(const mode of ['name','button','category','disabled','ctrl','meta','shift','alt','composing','ime-code','handled','working','unresolved','closed','overwrite','detached']){
    const {value,event,target,events}=fixture();event.key='Enter';const submit={disabled:mode==='disabled'};
    value.save={open:mode!=='closed',querySelector:selector=>selector==='[data-library-name]'?target:submit};value.overwrite={open:mode==='overwrite'};value.saveDraft=()=>events.push('save');
    if(['button','category'].includes(mode))event.target={};
    if(['ctrl','meta','shift','alt'].includes(mode))event[mode+'Key']=true;
    if(mode==='composing')event.isComposing=true;
    if(mode==='ime-code')event.keyCode=229;
    if(mode==='handled')event.defaultPrevented=true;
    if(mode==='working')value.working=true;
    if(mode==='unresolved')value.client.unresolved=true;
    if(mode==='detached')value.workspace.isConnected=false;
    value.handleSaveKey(event);assert.deepEqual(events,mode==='name'?['save']:[],mode);
    if(mode!=='handled')assert.equal(Boolean(event.defaultPrevented),mode==='name',mode);
  }
});

test('A successful gallery undo requests focus on the restored visible item or the gallery, never a tab',async()=>{
  for(const visible of [true,false]){
    const {value,gallery}=fixture(),item={id:'deleted',revision:'2',is_original:false,trashed:true,name:'Restored board'},row={dataset:{item:'deleted'}},status={};
    value.undo=[{id:item.id,revision:'2'}];value.client.get=async()=>({...item});value.run=async(_dialog,operation)=>operation(()=>{});
    value.mutation=async()=>{item.trashed=false;};value.categories=value.items=async()=>{};
    value.library.querySelector=selector=>selector==='[data-items]'?gallery:status;value.library.querySelectorAll=()=>visible?[row]:[];
    await LibraryPanel.prototype.undoDelete.call(value);
    assert.equal(value.focusAfterElement,visible?row:gallery);assert.equal(gallery.tabIndex,-1);assert.equal(value.undo.length,0);assert.equal(status.textContent,'');
  }
});

test('Opening Library resets undo and direct Rotation defers catalog admission until navigation',async()=>{
  const previous=globalThis.Option,controls=new Map(),{value}=fixture();
  globalThis.Option=class {constructor(text,value){this.text=text;this.value=value;}};
  try{
    value.savedId='saved';value.librarySession=4;
    value.library.querySelector=selector=>{if(!controls.has(selector))controls.set(selector,{replaceChildren(){},focus(){this.focused=true;}});return controls.get(selector);};
    value.show=()=>{};value.run=()=>{};
    value.openLibrary();assert.equal(value.view,'boards');assert.equal(value.librarySession,5);assert.deepEqual(value.undo,[]);assert.equal(value.selected,null);assert.equal(controls.get('[data-view="boards"]').focused,true);
    value.library.open=false;value.library.dataset={};
    value.run=()=>assert.fail('Direct Rotation must not open a catalog page first');
    value.switchLibraryView=()=>assert.fail('Direct Rotation must not open a record page first');
    const activations=[];
    value.clients=new Map(['Flagship','Note'].map(product=>[product,{product}]));
    value.rotation={directRotation:true,open:()=>activations.push(value.client.product)};
    for(const [product,client] of value.clients){
      value.workspace.draft={product};
      value.openLibrary();
      const reads=[];
      client.statusWhenIdle=async()=>{reads.push('status');client.owned=true;return {state:'ready'};};
      value.items=async()=>{assert.equal(value.client,client);reads.push('page');};
      await value.navigateLibraryItems(()=>{});
      await value.navigateLibraryItems(()=>{});
      assert.deepEqual(reads,['status','page','page']);
    }
    assert.deepEqual(activations,['Flagship','Note']);
  }finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
});
