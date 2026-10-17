import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryOrder,moveLibraryIdentity,libraryThumbnails,LIBRARY_THUMBNAILS} from '../custom_components/vestahome/frontend/library-panel.js';

function panel() {
  const value=Object.create(LibraryPanel.prototype);
  Object.assign(value,{library:{open:true},save:{open:false},edit:{},purge:{},undo:[],librarySession:1,undoOwner:1,client:{pending:{reserved:{nonce:'first'},descriptor:{command:'delete'}}}});
  return value;
}

test('Visible thumbnails read at most four payloads sequentially and fence generation before returning',async()=>{
  const entries=Array.from({length:LIBRARY_THUMBNAILS},(_,index)=>({id:String(index),revision:'2'})),scope={category_id:'category',trashed:false,generation:'9007199254740993'},events=[];
  let busy=false;
  const client={async get(id){assert.equal(busy,false);busy=true;events.push(id);await Promise.resolve();busy=false;return {id,revision:'2',category_id:'category',trashed:false,message:{synthetic:true}};},async page(operation,options){assert.equal(busy,false);assert.equal(operation,'page_items');assert.deepEqual(options,{category_id:'category',trashed:false,limit:1});events.push('fence');return {generation:scope.generation};}};
  const items=await libraryThumbnails(client,entries,scope,()=>events.push('valid'));
  assert.equal(items.length,4);assert.deepEqual(events,['0','valid','1','valid','2','valid','3','valid','fence','valid']);
  await assert.rejects(libraryThumbnails(client,[...entries,entries[0]],scope,()=>{}),{code:'invalid_library_request'});
  assert.deepEqual(await libraryThumbnails({},[],null,()=>{}),[]);
});

test('Thumbnail mismatches, changed generations, failed reads and detached sessions expose no partial batch',async()=>{
  const entries=[{id:'first',revision:'1'},{id:'second',revision:'1'}],scope={category_id:'category',trashed:false,generation:'4'};
  for(const mode of ['identity','revision','category','lifecycle','generation','failure','detach']){
    let reads=0,fences=0;const client={async get(id){reads++;if(mode==='failure')throw new Error('synthetic read failure');return {id:mode==='identity'?'different':id,revision:mode==='revision'?'2':'1',category_id:mode==='category'?'other':'category',trashed:mode==='lifecycle'};},async page(){fences++;return {generation:'5'};}};
    await assert.rejects(libraryThumbnails(client,entries,scope,()=>{if(mode==='detach')throw new Error('detached');}),mode==='failure'?/synthetic read failure/:mode==='detach'?/detached/:{code:mode==='generation'?'stale_page':'stale_revision'});
    assert.equal(reads,mode==='generation'?2:1);assert.equal(fences,mode==='generation'?1:0);
  }
});

test('Permanent Library retains only five undo references and deduplicates receipt replay',()=>{
  const value=panel();
  for(let index=0;index<6;index++){value.client.pending.reserved.nonce=String(index);value.recordResult('delete',{references:[{id:String(index),revision:'2'}]});}
  assert.deepEqual(value.undo.map(entry=>entry.id),['1','2','3','4','5']);
  value.recordResult('delete',{references:[{id:'5',revision:'2'}]});
  assert.equal(value.undo.length,5);
  assert.deepEqual(Object.keys(value.undo[0]),['id','revision']);
});

test('Ordering gathers metadata pages with one generation, scope and hard request budget',async()=>{
  let calls=0,validations=0;const cursor={opaque:'cursor'};
  const client={page:async(operation,options)=>{assert.equal(operation,'page_items');assert.equal(options.category_id,'category');assert.equal(options.trashed,false);assert.equal(options.limit,64);calls++;assert.equal(options.cursor,calls===1?null:cursor);return {generation:'9007199254740993',entries:[{id:String(calls),revision:'2'}],next_cursor:calls===1?cursor:null};}};
  const snapshot=await libraryOrder(client,'page_items',{category_id:'category',trashed:false},()=>validations++);
  assert.equal(snapshot.generation,'9007199254740993');assert.equal(validations,2);assert.deepEqual(snapshot.entries.map(entry=>entry.id),['1','2']);
});

test('Ordering rejects stale, repeated, interrupted or oversized metadata without returning a partial order',async()=>{
  for(const mode of ['stale','repeat','oversize','empty']){
    let calls=0,total=0;
    const client={page:async()=>{calls++;const size=mode==='oversize'?64:mode==='empty'?0:1;return {generation:mode==='stale'?String(calls):'1',entries:Array.from({length:size},()=>({id:mode==='repeat'?'same':String(total++),revision:'1'})),next_cursor:{page:calls}};}};
    await assert.rejects(libraryOrder(client,'page_categories',{},()=>{}),{code:mode==='stale'?'stale_page':mode==='repeat'?'invalid_order':'operation_too_large'});
    assert.ok(calls<=79);
  }
  await assert.rejects(libraryOrder({page:async()=>({generation:'1',entries:[],next_cursor:null})},'page_categories',{},()=>{throw new Error('detached');}),/detached/);
});

test('Ordering admits exactly 5000 identities and preserves Saved last without mutating metadata',async()=>{
  let offset=0;const snapshot=await libraryOrder({page:async()=>{const count=Math.min(64,5000-offset),entries=Array.from({length:count},()=>({id:String(offset++),revision:'1'}));return {generation:'9',entries,next_cursor:offset===5000?null:{position:offset}};}},'page_categories',{},()=>{});
  assert.equal(snapshot.entries.length,5000);
  const entries=[{id:'a'},{id:'b'},{id:'saved'}];assert.deepEqual(moveLibraryIdentity(entries,'b',-1,'saved'),['b','a','saved']);
  assert.deepEqual(entries.map(entry=>entry.id),['a','b','saved']);
  for(const [id,direction] of [['a',-1],['b',1],['saved',-1]])assert.equal(moveLibraryIdentity(entries,id,direction,'saved'),null);
  assert.throws(()=>moveLibraryIdentity(entries,'missing',1,'saved'),{code:'stale_generation'});
  assert.throws(()=>moveLibraryIdentity(entries,'a',0,'saved'),{code:'invalid_order'});
});

test('Reconciled category mutations refresh categories and close nested confirmation exactly once',async()=>{
  for(const command of ['rename_category','delete_category']){
    const value=panel(),events=[],status={textContent:''};const dialog={querySelector:()=>status,close:()=>events.push('close')};
    value.categoryEdit=command==='rename_category'?dialog:{};value.categoryDelete=command==='delete_category'?dialog:{};
    value.client.pending.descriptor.command=command;value.refreshCategory=async valid=>{valid();events.push('refresh');};
    await value.confirmRecovered(dialog,{references:[]},()=>events.push('valid'));
    assert.deepEqual(events,['valid','refresh','close']);assert.equal(value.undo.length,0);
  }
});

test('Category rename retains name-field focus after async admission; removal stays Cancel-first',async()=>{
  for(const rename of [true,false]){
    const value=panel(),focused=[],dialog={open:true,querySelector:selector=>({textContent:'',focus:()=>focused.push(selector)})};
    value.workspace={isConnected:true};value.buttons=()=>{};value.epoch=1;value.working=false;value.library.querySelector=()=>({textContent:''});
    if(rename)value.categoryEdit=dialog;else value.categoryDelete=dialog;
    await value.run(value.library,async()=>{value.focusAfter=dialog;});
    assert.deepEqual(focused,[rename?'[data-library-name]':'[data-close]']);
  }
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
