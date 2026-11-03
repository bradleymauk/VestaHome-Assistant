import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryOrder,moveLibraryIdentity,insertLibraryIdentity,libraryThumbnails,LIBRARY_THUMBNAILS,libraryCategoryRows,libraryItemCommand,libraryTrashed,libraryDeletedSelection,LIBRARY_RECOVERY_LIMIT} from '../custom_components/vestahome/frontend/library-panel.js';
import {navigationRoot} from './library-test-dom.mjs';

test('Deleted selection follows Ctrl toggle and Shift ranges in visible order, never off-page identities',()=>{
  const entries=['a','b','c','d'].map(id=>({id}));assert.equal(LIBRARY_RECOVERY_LIMIT,64);
  assert.deepEqual(libraryDeletedSelection(entries,['off-page'],'b'),{identities:['b'],anchor:'b'});
  assert.deepEqual(libraryDeletedSelection(entries,['a','b'],'b',{toggle:true}),{identities:['a'],anchor:'b'});
  assert.deepEqual(libraryDeletedSelection(entries,['d'],'a',{range:true,anchor:'c'}),{identities:['a','b','c'],anchor:'c'});
  assert.deepEqual(libraryDeletedSelection(entries,['d'],'a',{range:true,toggle:true,anchor:'b'}),{identities:['a','b','d'],anchor:'b'});
  assert.deepEqual(libraryDeletedSelection(entries,['d'],'a',{range:true,anchor:'off-page'}),{identities:['a'],anchor:'a'});
  assert.throws(()=>libraryDeletedSelection(entries,[],'missing'),{code:'stale_revision'});
});

test('Committed bulk recovery is refresh-only after lost-reply reconciliation, never another mutation',async()=>{
  const value=panel(),events=[];value.client.pending.descriptor.command='restore_selected';value.bulkCapture=null;value.library.querySelector=()=>({textContent:''});value.finishBulkRecovery=async(result,_valid,capture)=>events.push([result.affected,capture]);value.purge.open=false;
  await value.confirmRecovered(value.library,{affected:'2',references:[]},()=>{});assert.deepEqual(events,[['2',null]]);
});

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
    value.library=navigationRoot({querySelector(selector){if(!nodes.has(selector))nodes.set(selector,{style:{},value:'category',replaceChildren(){},textContent:''});return nodes.get(selector);},querySelectorAll(){return [];}});
    value.view='saved';value.categoryPage={generation:mode==='same'?'4':'3'};value.selected={id:'old'};
    value.drawCategoryRail=ready=>events.push(['rail',Boolean(ready)]);value.clearSelection=()=>{value.selected=null;};value.drawItems=async()=>events.push(['draw']);
    value.client={page:async()=>itemPage};value.categories=async()=>{events.push(['categories']);value.categoryPage={generation:mode==='stale'?'5':'4'};};
    const valid=()=>{if(mode==='detached')throw new Error('detached');};
    if(mode==='stale'||mode==='detached'){
      await assert.rejects(value.items(null,valid),mode==='stale'?{code:'stale_page'}:/detached/);
      assert.deepEqual(value.pageEntries,[]);assert.equal(value.selected,null);assert.equal(value.pageScope,null);assert.equal(value.railReady,false);assert.deepEqual(events,mode==='stale'?[['categories'],['rail',false]]:[['rail',false]]);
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
    value.workspace={isConnected:true};value.buttons=()=>{};value.epoch=1;value.working=false;value.library.querySelector=()=>({textContent:''});value.library.querySelectorAll=()=>[];
    if(rename)value.categoryEdit=dialog;else value.categoryDelete=dialog;
    await value.run(value.library,async()=>{value.focusAfter=dialog;});
    assert.deepEqual(focused,[rename?'[data-library-name]':'[data-close]']);
  }
});

test('Nested review focus supersedes a validation field in its parent dialog',async()=>{
  const value=panel(),focused=[],dialog={open:true,contains:()=>false,querySelector:()=>({focus:()=>focused.push('cancel')})};
  value.workspace={isConnected:true};value.buttons=()=>{};value.epoch=1;value.working=false;value.library.querySelector=()=>({textContent:''});value.library.querySelectorAll=()=>[];
  await value.run(value.library,async()=>{value.focusAfter=dialog;value.focusAfterElement={isConnected:true,disabled:false,focus:()=>focused.push('parent-name')};});
  assert.deepEqual(focused,['cancel']);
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

test('Original lifecycle routing never submits an immutable identity as a user mutation',()=>{
  const item={id:'original',revision:'9007199254740993',is_original:true};
  for(const [command,expected] of [['delete','hide_original'],['restore','restore_original'],['purge','purge_original'],['move','move_original'],['new-category','move_graphic_to_new_category']])assert.deepEqual(libraryItemCommand(command,item,'9007199254740994'),{command:expected,args:{identity:item.id,revision:item.revision,generation:'9007199254740994'}});
  assert.throws(()=>libraryItemCommand('rename',item,'1'),{code:'invalid_library_request'});
  assert.deepEqual(libraryItemCommand('move',{id:'user',revision:'2'},'3'),{command:'move',args:{identity:'user',revision:'2'}});
  assert.equal(libraryTrashed({...item,hidden:false,purged:false}),false);assert.equal(libraryTrashed({...item,hidden:true,purged:false}),true);
});

test('Mixed carousel reads typed originals and users without a collection payload cache',async()=>{
  const entries=[{id:'original',revision:'2',is_original:true},{id:'user',revision:'3',is_original:false}],calls=[];
  const client={get:async(id,op)=>{calls.push([id,op]);return {id,revision:id==='original'?'2':'3',is_original:id==='original',hidden:false,purged:false,trashed:false,category_id:'category'};},page:async()=>({generation:'4'})};
  const items=await libraryThumbnails(client,entries,{category_id:'category',trashed:false,generation:'4'},()=>{});assert.equal(items.length,2);assert.deepEqual(calls,[['original','get_original'],['user','get']]);
  client.get=async()=>({id:'original',revision:'2',is_original:false,trashed:false,category_id:'category'});await assert.rejects(libraryThumbnails(client,entries,{category_id:'category',trashed:false,generation:'4'},()=>{}),{code:'stale_revision'});
});

test('Dragging an original to a category uses the captured generation and original move owner',async()=>{
  const value=Object.create(LibraryPanel.prototype),events=[];value.library={querySelector:()=>({textContent:''})};
  value.client={get:async(id,op)=>{assert.equal(op,'get_original');return {id,revision:'2',is_original:true,hidden:false,purged:false,category_id:'old'};}};
  value.run=async(_dialog,op)=>op(()=>{});value.mutation=async(command,args)=>events.push({command,args});value.categories=value.items=async()=>{};
  await value.applyDrop({kind:'item',id:'original',is_original:true,revision:'2',generation:'8',category_id:'old'},{kind:'move',id:'new'});
  assert.deepEqual(events,[{command:'move_original',args:{identity:'original',revision:'2',generation:'8',category_id:'new'}}]);
});

test('Restoring a bundled original with an active replacement requires review, not mutation',async()=>{
  const value=panel(),calls=[];value.selected={id:'original',is_original:true};value.pageScope={generation:'9'};value.client.originalReview=async()=>({generation:'9',target_id:'replacement'});value.showItemConfirmation=command=>calls.push(command);value.run=async(_dialog,operation)=>operation(()=>{});value.mutation=()=>assert.fail('No mutation before confirmation');
  await value.changeItem('restore');assert.deepEqual(calls,['restore']);
});

test('Shared restore checks admitted original detail without demanding overwrite rights for an unlinked original',async()=>{
  for(const mode of ['unlinked','linked','retired-link','stale']){
    const value=panel(),entry={id:'original',is_original:true,revision:'2'},reads=[];value.client.owned=true;
    value.client.get=async(id,op)=>{reads.push([id,op]);if(id==='replacement')return {id,trashed:mode==='retired-link'};return {...entry,revision:mode==='stale'?'3':'2',replacement_id:['linked','retired-link'].includes(mode)?'replacement':null};};
    value.client.originalReview=async()=>{assert.equal(mode,'linked');reads.push('review');return {generation:'9',overlay_revision:'2',target_id:'replacement'};};
    if(mode==='stale')await assert.rejects(value.hasRestoreConflict([entry],'9',()=>{}),{code:'stale_generation'});
    else assert.equal(await value.hasRestoreConflict([entry],'9',()=>{}),mode==='linked');
    assert.deepEqual(reads,mode==='linked'?[['original','get_original'],['replacement',undefined],'review']:mode==='retired-link'?[['original','get_original'],['replacement',undefined]]:[['original','get_original']]);
  }
});

test('Five deletion undos retain typed original references, not board payloads, and deduplicate replay',()=>{
  const value=panel();value.recordResult('hide_original',{references:[{id:'original',revision:'2'}]});value.recordResult('hide_original',{references:[{id:'original',revision:'2'}]});
  assert.deepEqual(value.undo,[{id:'original',revision:'2',is_original:true}]);
});

test('Undo reveals the restored card window before assigning native focus without another mutation',async()=>{
  const value=panel(),gallery={},restored={dataset:{item:'restored'}},nodes={textContent:''},mutations=[];let reads=0,draws=0;
  value.view='graphics';value.galleryOffset=0;value.pageEntries=Array.from({length:5},(_,index)=>({id:index===4?'restored':String(index)}));value.undo=[{id:'restored',revision:'2'}];
  value.library.querySelector=selector=>selector==='[data-items]'?gallery:nodes;value.library.querySelectorAll=()=>draws?[restored]:[];
  value.run=async(_dialog,action)=>action(()=>{});value.client.get=async()=>({id:'restored',revision:'2',trashed:reads++===0,is_original:false});value.mutation=async(command,args)=>mutations.push([command,args]);value.categories=value.items=async()=>{};
  value.drawItems=async valid=>{valid();draws++;assert.equal(value.galleryOffset,4);};
  await value.undoDelete();assert.equal(draws,1);assert.equal(value.focusAfterElement,restored);assert.equal(mutations.length,1);assert.equal(value.undo.length,0);
});

test('Original undo revalidates visibility, revision and link before attempting any restoration',async()=>{
  for(const mode of ['good','replaced','stale']){
    const value=panel(),events=[],nodes={textContent:''};value.library.querySelector=()=>nodes;value.library.querySelectorAll=()=>[];value.undo=[{id:'original',revision:'2',is_original:true}];
    value.run=async(_dialog,op)=>op(()=>{});let reads=0;value.client.get=async(_id,op)=>{assert.equal(op,'get_original');reads++;return {id:'original',name:'Candle',revision:mode==='stale'?'3':'2',is_original:true,hidden:reads===1,purged:false,replacement_id:mode==='replaced'?'user':null};};value.client.page=async()=>({generation:'9'});value.mutation=async(command,args)=>events.push({command,args});value.categories=value.items=async()=>{};
    if(mode==='good'){await value.undoDelete();assert.deepEqual(events,[{command:'restore_original',args:{identity:'original',revision:'2',generation:'9'}}]);assert.equal(value.undo.length,0);}else{await assert.rejects(value.undoDelete(),{code:mode==='stale'?'stale_revision':'stale_catalog_review'});assert.deepEqual(events,[]);assert.equal(value.undo.length,1);}
  }
});

test('Reconciled catalog replacement closes Save without creating or replaying a new mutation',async()=>{
  const value=panel(),events=[];value.save.open=true;value.client.pending.descriptor.command='replace_original';value.saved=()=>events.push('saved');const dialog={querySelector:()=>({textContent:''})};
  await value.confirmRecovered(dialog,{references:[{id:'replacement',revision:'1'}]},()=>{});assert.deepEqual(events,['saved']);assert.equal(value.undo.length,0);
});

test('Saving a bundled name reviews the actual existing payload before any create or replacement',async()=>{
  const value=panel(),events=[],nodes=new Map();value.save={querySelector(selector){if(!nodes.has(selector))nodes.set(selector,{value:selector==='[data-library-name]'?' Candle ':'Saved'});return nodes.get(selector);}};
  value.overwrite={querySelector(selector){if(!nodes.has('overwrite'+selector))nodes.set('overwrite'+selector,{textContent:'',focus:()=>events.push('cancel-focus')});return nodes.get('overwrite'+selector);}};
  const review={original_id:'original',generation:'9',target_id:'replacement',message:{synthetic:'existing replacement'}};value.capture={message:{synthetic:'draft'}};value.names={normalize:value=>value.trim()};
  value.run=async(_dialog,op)=>op(()=>{});value.checkCapture=()=>{};value.client.catalog=true;value.client.originalReview=async(name,byName)=>{assert.equal(name,'Candle');assert.equal(byName,true);return review;};value.client.find=()=>assert.fail('Reserved name must not use user collision path');value.mutation=()=>assert.fail('Review is not consent');value.board=(_element,message)=>events.push(message);value.show=dialog=>assert.equal(dialog,value.overwrite);
  // saveDraft intentionally starts run without returning it; retain the task in
  // this test owner so the assertions cover completion, not just admission.
  let task;const run=value.run;value.run=(...args)=>(task=run(...args));value.saveDraft();await task;
  assert.deepEqual(value.target,{review});assert.deepEqual(events,[review.message,'cancel-focus']);assert.match(nodes.get('overwritep').textContent,/previous saved replacement/);
});

test('Moving an original to a new category submits one generation-fenced atomic command',async()=>{
  const value=panel(),events=[],select={options:[],insertBefore(option){this.options.push(option);},value:''};value.library.querySelector=()=>select;value.savedId='saved';
  value.editTarget={id:'original',revision:'2',is_original:true};value.editGeneration='7';value.editMode='new-category';value.edit={querySelector:()=>({value:'Events'}),close:()=>events.push('close')};value.names={normalize:value=>value};value.run=async(_dialog,op)=>op(()=>{});
  value.mutation=async(command,args)=>{events.push({command,args});return {references:[{id:'category',revision:'1'},{id:'original',revision:'3'}]};};value.categories=value.items=async()=>{};value.client.get=async()=>({id:'category',name:'Events'});
  const prior=globalThis.Option;globalThis.Option=class{constructor(text,value){this.text=text;this.value=value;}};
  try{await value.submitEdit();}finally{if(prior===undefined)delete globalThis.Option;else globalThis.Option=prior;}
  assert.deepEqual(events,[{command:'move_graphic_to_new_category',args:{identity:'original',revision:'2',generation:'7',name:'Events'}},'close']);assert.equal(select.value,'category');
});
