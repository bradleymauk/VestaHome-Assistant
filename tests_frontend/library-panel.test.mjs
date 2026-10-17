import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryOrder,moveLibraryIdentity,insertLibraryIdentity,libraryThumbnails,LIBRARY_THUMBNAILS,libraryCategoryRows} from '../custom_components/vestahome/frontend/library-panel.js';

test('Drag insertion preserves complete membership, before/after placement and Saved last',()=>{
  const entries=['a','b','c','saved'].map(id=>({id})),before=structuredClone(entries);
  assert.deepEqual(insertLibraryIdentity(entries,'c','a'),['c','a','b','saved']);
  assert.deepEqual(insertLibraryIdentity(entries,'a','c',true),['b','c','a','saved']);
  assert.deepEqual(insertLibraryIdentity(entries,'a','saved',false,'saved'),['b','c','a','saved']);
  assert.equal(insertLibraryIdentity(entries,'a','b'),null);assert.equal(insertLibraryIdentity(entries,'b','b'),null);assert.deepEqual(entries,before);
  for(const args of [['saved','a',false],['a','saved',true]])assert.throws(()=>insertLibraryIdentity(entries,...args,'saved'),{code:'protected_category'});
  assert.throws(()=>insertLibraryIdentity(entries,'missing','a'),{code:'invalid_order'});
  assert.throws(()=>insertLibraryIdentity([{id:'a'},{id:'a'}],'a','a'),{code:'invalid_order'});
});

test('Drop ordering validates the captured generation and both visible revisions before mutation',async()=>{
  for(const mode of ['good','generation','source','target']){
    const value=Object.create(LibraryPanel.prototype),events=[];value.library={querySelector:()=>({textContent:''})};value.savedId='saved';
    value.client={page:async()=>({generation:mode==='generation'?'5':'4',entries:[{id:'a',revision:mode==='source'?'2':'1'},{id:'b',revision:mode==='target'?'2':'1'},{id:'c',revision:'1'}],next_cursor:null})};
    value.run=async(_dialog,operation)=>operation(()=>{});value.mutation=async(command,args)=>events.push({command,args});value.categories=async()=>{};value.items=async()=>{};
    const task=value.applyDrop({kind:'item',id:'a',revision:'1',scope:'category',generation:'4'},{kind:'item',id:'b',revision:'1',after:true});
    if(mode==='good'){await task;assert.deepEqual(events,[{command:'reorder_items',args:{category_id:'category',identities:['b','a','c'],generation:'4'}}]);}else{await assert.rejects(task,{code:mode==='generation'?'stale_generation':'stale_revision'});assert.deepEqual(events,[]);}
  }
});

test('Category rail uses bounded page counts, protected Saved last and unknown off-page selection',()=>{
  const page={entries:[{id:'a',name:'Birthday',active_count:'3',deleted_count:'1'},{id:'saved',name:'Saved',active_count:'2',deleted_count:'0'}],counts:{active:'9007199254740993',deleted:'4',saved_active:'2',saved_deleted:'0'}};
  const before=structuredClone(page),rows=libraryCategoryRows(page,{id:'other',name:'Other'},'saved');
  assert.deepEqual(rows.map(row=>[row.id,row.count]),[['','9007199254740993'],['a','3'],['other',null],['saved','2']]);assert.deepEqual(page,before);
  assert.deepEqual(libraryCategoryRows(page,{id:'a'},'saved',true).map(row=>row.count),['4','1','0']);
  const large={...page,entries:Array.from({length:32},(_,index)=>({id:String(index),name:'Category',active_count:'0',deleted_count:'0'}))};
  assert.equal(libraryCategoryRows(large,{id:'extra',name:'Extra'},'saved').length,35);
});

function panel() {
  const value=Object.create(LibraryPanel.prototype);
  Object.assign(value,{library:{open:true},save:{open:false},edit:{},purge:{},undo:[],librarySession:1,undoOwner:1,client:{pending:{reserved:{nonce:'first'},descriptor:{command:'delete'}}}});
  return value;
}

test('Item refresh never admits rail counts or destructive targets from a different generation',async()=>{
  for(const mode of ['same','refresh','stale','detached']){
    const value=Object.create(LibraryPanel.prototype),events=[],nodes=new Map(),itemPage={generation:'4',entries:[{id:'item'}],next_cursor:null};
    value.library={querySelector(selector){if(!nodes.has(selector))nodes.set(selector,{value:'category',replaceChildren(){},textContent:''});return nodes.get(selector);},querySelectorAll(){return [];}};
    value.view='saved';value.categoryPage={generation:mode==='same'?'4':'3'};value.selected={id:'old'};
    value.drawCategoryRail=ready=>events.push(['rail',Boolean(ready)]);value.clearSelection=()=>{value.selected=null;};value.drawItems=async()=>events.push(['draw']);
    value.client={page:async()=>itemPage};value.categories=async()=>{events.push(['categories']);value.categoryPage={generation:mode==='stale'?'5':'4'};};
    const valid=()=>{if(mode==='detached')throw new Error('detached');};
    if(mode==='stale'||mode==='detached'){
      await assert.rejects(value.items(null,valid),mode==='stale'?{code:'stale_page'}:/detached/);
      assert.deepEqual(value.pageEntries,[]);assert.equal(value.selected,null);assert.equal(value.pageScope,null);assert.deepEqual(events.at(-1),mode==='stale'?['categories']:['rail',false]);
    }else{await value.items(null,valid);assert.equal(value.pageScope.generation,'4');assert.deepEqual(events.at(-1),['rail',true]);assert.equal(events.some(event=>event[0]==='categories'),mode==='refresh');}
  }
});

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
