import {createBoardOverwriteReview,LibraryClient,readLibraryBoardEnvelope} from '../../custom_components/vestahome/frontend/library-client.js';
import {createOwnedLibraryConsent} from '../../custom_components/vestahome/frontend/owned-library-ui.js';
import {installLibrarySurfaceActions} from '../../custom_components/vestahome/frontend/library-surface-actions.js';
import assert from 'node:assert/strict';
import test from 'node:test';
import {timing} from './workflow-timing-fixture.mjs';
import './library-session.mjs';
import {LibraryCategoryRail} from '../../custom_components/vestahome/frontend/library-category-rail.js';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryNames} from '../../custom_components/vestahome/frontend/library-names.js';
import {LibraryRecordRotations} from '../../custom_components/vestahome/frontend/library-record-rotations.js';
import {LibrarySavedDrag} from '../../custom_components/vestahome/frontend/library-saved-drag.js';
import {rotationCategoryCreation} from '../../custom_components/vestahome/frontend/rotation-category-creation.js';
import {captureBoardView} from '../../custom_components/vestahome/frontend/record-read-scope.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

test('A retired Board window cannot publish after its category reply arrives',async()=>{
  const presentation=new LibraryBoardPresentation(),adopted=[],published=[];
  let release,started;
  const held=new Promise(resolve=>{release=resolve;});
  const reading=new Promise(resolve=>{started=resolve;});
  const read=(id,generation,readCategories)=>presentation.loadWindow(current=>current,ticket=>({
    prepare:()=>readLibraryBoardEnvelope(()=>({page:{generation,entries:[{id}]}}),readCategories,ticket.check),
    adopt:result=>adopted.push(result.page.entries[0].id),
    paint:result=>published.push(result.page.entries[0].id),
  }));
  const earlier=read('catalog','7',()=>{started();return held;});
  await reading;
  await read('record','8',()=>({generation:'8'}));
  release({generation:'7'});
  await assert.rejects(earlier,{code:'owned_cancelled'});
  assert.deepEqual(adopted,['record']);
  assert.deepEqual(published,['record']);
});

const collection='11111111-1111-4111-8111-111111111111';
const saved='22222222-2222-4222-8222-222222222222';
const board='33333333-3333-4333-8333-333333333333';
const nonce='44444444-4444-4444-8444-444444444444';
const noteCursor=(generation,kind,category,trashed,position,identity)=>({
  collection_id:collection,generation,scope:[kind,category,trashed,'Note'],position:String(position),identity,
});

for(const product of ['Flagship','Note'])test(`${product} Board reads cannot paint after an expander round trip`,async()=>{
  const owner={workspace:{},library:{open:true},view:'saved',librarySession:1,
    boardNavigation:product==='Note'?{}:null,recordRotations:{section:'boards',navigationRevision:0}};
  const presentation=new LibraryBoardPresentation(()=>captureBoardView(owner));
  const viewing=presentation.captureView(),reply=Promise.withResolvers();
  const earlier=presentation.loadWindow(active=>()=>active()&&viewing(),()=>({
    prepare:()=>reply.promise,adopt:()=>assert.fail('The retired Board scope must not adopt.'),
    paint:()=>assert.fail('The retired Board scope must not render.'),
  }));
  owner.recordRotations.section='rotations';owner.recordRotations.navigationRevision++;
  owner.recordRotations.section='boards';owner.recordRotations.navigationRevision++;
  reply.resolve({});
  await assert.rejects(earlier,{code:'owned_cancelled'});
  assert.equal(presentation.captureView()(),true);
});

test('A held Note preview drains while only the newest Board selection waits',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set()),host=root.querySelector('[data-items]');
  library.view='saved';
  library.selected=new Set();
  library.reviewPage={connection:library.client.generation,collection,revision:'1',generation:'1'};
  library.client.ownedPolicy=async()=>({collection,policy_revision:'1',generation:'1'});
  const rows=[board,nonce,saved].map((id,index)=>({id,name:'Board '+index,revision:'1',category_id:saved}));
  library.reconcileBoardRows(rows,null,false);
  const entered=Promise.withResolvers(),held=Promise.withResolvers(),reads=[],paints=[];
  library.readPreview=async row=>{
    reads.push(row.id);
    if(row.id===board){entered.resolve();await held.promise;}
    return {...row,device_type:'Note',trashed:false};
  };
  library.paintPreview=row=>paints.push(row.id);
  const first=library.selectRow(rows[0],library.epoch);
  await entered.promise;
  const middle=library.selectRow(rows[1],library.epoch);
  const latest=library.selectRow(rows[2],library.epoch);
  assert.deepEqual([...library.selected],[saved]);
  assert.deepEqual(reads,[board]);
  held.resolve();
  await Promise.all([first,middle,latest]);
  assert.deepEqual(reads,[board,saved]);
  assert.deepEqual(paints,[saved]);
}));

test('Shared overwrite review displays the exact prepared frame for the captured revision',async()=>{
  const before={version:1,rows:3,columns:15,bits:[]},after=Object.freeze({...before,bits:Object.freeze(['prepared'])});
  const shown=[];
  const review=createBoardOverwriteReview({id:board,revision:'2',name:'Reviewed Note',message:before},
    ()=>{},(...args)=>{shown.push(args);return true;});
  assert.equal(await review({arguments:{identity:board,revision:'1',message:after}}),false);
  assert.equal(await review({arguments:{identity:board,revision:'2',message:after}}),true);
  assert.deepEqual(shown,[['Reviewed Note',before,after]]);
});

test('Note source previews retire with the expander and refill the same tile on return',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set());
  const row={id:board,name:'Note source',revision:'1',category_id:saved};
  const frame={...row,device_type:'Note',trashed:false,message:{device_type:'Note'}};
  const held=Promise.withResolvers();
  let navigation=1,reads=0,paints=0;
  library.view='boards';
  library.selected=new Set();
  library.reviewPage={connection:library.client.generation};
  library.sourceNavigation=()=>navigation;
  library.thumbnail=(_button,item)=>{if(item===frame)paints++;};
  library.readPreview=()=>++reads===1?held.promise:Promise.resolve(frame);
  const binding=library.renderRow(row,library.epoch);
  library.rowBindings.set(board,binding);

  const old=library.fillThumbnail(binding,library.epoch);
  navigation=null;
  library.fillSourceThumbnails();
  assert.equal(reads,1);
  navigation=3;
  held.resolve(frame);
  await old;
  assert.equal(paints,0);
  assert.equal(binding.item,null);

  await library.fillThumbnail(binding,library.epoch);
  assert.equal(reads,2);
  assert.equal(paints,1);
  assert.equal(library.rowBindings.get(board),binding);
  assert.equal(binding.item,frame);
}));

for(const count of [3,73])test(`Note bulk drop verifies counts and ${count===3?'stops at an uncertain original':'settles all 73 Boards'}`,{timeout:15000},()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set());
  const destination='55555555-5555-4555-8555-555555555555';
  const rows=[board,nonce,...Array.from({length:count-2},(_,index)=>`${(index+100).toString(16).padStart(8,'0')}-6666-4666-8666-666666666666`)].map(id=>({
    id,name:id,revision:'1',category_id:saved,category_name:'Saved',
    is_original:false,can_delete:true,can_restore:false,can_purge:false,
  }));
  let generation=1,receipt,original;
  const commands=[];
  let itemReads=0,metadataReads=0;
  const secondWrite=Promise.withResolvers(),allowSecondWrite=Promise.withResolvers();
  const thirdWrite=Promise.withResolvers(),allowThirdWrite=Promise.withResolvers();
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload),model={product:'Note',generation:String(generation),policy_revision:'1'};
    if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
    if(request.op==='items'){
      itemReads++;
      const matching=rows.filter(row=>row.category_id===request.category_id);
      const offset=Number(request.cursor?.position??0),entries=matching.slice(offset,offset+request.limit).map(row=>({...row}));
      const next=offset+entries.length;
      assert.equal(request.recent,true);
      return packet({...model,entries,next_cursor:next<matching.length?noteCursor(model.generation,'items-recent',request.category_id,false,next,entries.at(-1).id):null,
        ...(request.include_categories?{category_page:{...model,counts:{active:String(count),deleted:'0'},entries:[
          {id:saved,name:'Saved',active_count:String(rows.filter(row=>row.category_id===saved).length)},
          {id:destination,name:'Destination',active_count:String(rows.filter(row=>row.category_id===destination).length)},
        ],next_cursor:null}}:{})});
    }
    if(request.op==='get_boards'){metadataReads++;return packet(moveMetadata(request,rows));}
    if(request.op==='categories')assert.fail('The complete category page should be reused from the Board reply.');
    if(request.op==='reconcile_direct'){
      assert.equal(request.nonce,original.nonce);
      assert.equal(request.generation,original.generation);
      return packet(receipt);
    }
    assert.equal(request.op,'direct');
    assert.equal(request.policy_revision,model.policy_revision);
    assert.equal(request.generation,model.generation);
    assert.ok(request.nonce);
    assert.notEqual(request.nonce,original?.nonce);
    original=request;
    if(library.category===saved)assert.equal(library.rowBindings.size,count-commands.length);
    assert.equal(library.categoryProjection.entries.find(row=>row.id===destination).active_count,String(commands.length));
    if(count===73&&commands.length===1){secondWrite.resolve();await allowSecondWrite.promise;}
    if(count===73&&commands.length===2){thirdWrite.resolve();await allowThirdWrite.promise;}
    const row=rows.find(row=>row.id===request.arguments.identity);
    assert.equal(row.revision,request.arguments.revision);
    commands.push(row.id);row.revision='2';row.category_id=destination;
    receipt={generation:String(++generation),references:[[row.id,row.revision]],affected:null};
    if(count===3&&commands.length===2)throw Error('lost response');
    return packet(receipt);
  }},()=>null);
  await library.refresh('saved',saved);
  await library.selectAllRecordBoards();
  assert.equal(library.selected.size,count);
  const initialReads=itemReads;
  const gesture=dragBoard(library,library.rowBindings.get(board).row);
  const dropping=gesture.drop(library.categoryRail.querySelectorAll('[data-category-id]').find(row=>row.dataset.categoryId===destination));
  if(count!==3){
    try{
      await Promise.race([secondWrite.promise,dropping.then(()=>assert.fail('Move settled before its second write'))]);
      await library.refresh('saved',destination);
      assert.equal(library.category,destination);
      assert.equal(library.rowBindings.size,1);
      assert.ok(library.rowBindings.has(board));
      allowSecondWrite.resolve();
      await Promise.race([thirdWrite.promise,dropping.then(()=>assert.fail('Move settled before its third write'))]);
      assert.equal(library.categoryProjection.entries.find(row=>row.id===destination).active_count,'2');
      assert.deepEqual(library.rowBindings.get(nonce)?.record,
        {...rows[1],category_name:'Destination'},'The verified receipt paints the arriving row before the batch settles');
      assert.equal(library.completePage,true);
    }finally{allowSecondWrite.resolve();allowThirdWrite.resolve();}
    await dropping;
    assert.equal(itemReads,initialReads+1,'Only the explicit destination visit should read another Board page');
    assert.equal(metadataReads,5,'Verify the entire selection in batches of at most 16');
    assert.deepEqual(commands,rows.map(row=>row.id));
    assert.equal(library.client.unresolved,false);
    await library.selectAllRecordBoards();
    assert.equal(library.selected.size,count);
    assert.equal(library.categoryProjection.entries.find(row=>row.id===destination).active_count,String(count));
    return;
  }
  await dropping;
  assert.deepEqual(commands,[board,nonce]);
  assert.equal(library.client.unresolved,true);
  assert.equal(library.rowBindings.size,2,'The held original must not be projected as a confirmed move');
  await library.change('reconcile');
  assert.deepEqual(commands,[board,nonce],'Recovery must not send a third move or resend the second');
  assert.equal(library.rowBindings.size,1);
}));

function moveMetadata(request,rows){
  assert.equal(request.metadata_only,true);
  assert.equal(request.product,'Note');
  return {generation:request.generation,entries:request.identities.map(id=>({
    device_type:'Note',can_move:true,is_original:false,trashed:false,captured_utc:'2026-01-01T00:00:00Z',deleted_utc:null,
    ownership:{owner_group:null,creator_computer:null,private:false,lineage:id},...rows.find(row=>row.id===id),
  }))};
}

function dragBoard(library,row){
  library.host.open=true;
  const dataTransfer={types:[],clearData(){this.types=[];},setData(type){this.types.push(type);}};
  const event=target=>({target,dataTransfer,preventDefault(){this.prevented=true;},stopImmediatePropagation(){}});
  const listeners=library.host.listeners,start=event(row);
  listeners.get('dragstart')(start);
  assert.ok(!start.prevented&&library.savedDrag.source,'The shared Saved handler must admit the Board');
  return {
    accepts:target=>{const hover=event(target);listeners.get('dragover')(hover);return Boolean(hover.prevented);},
    drop:target=>listeners.get('drop')(event(target)),
  };
}

function noteLibrary(root,values){
  const rail=new LibraryCategoryRail({host:recordNode()});
  const library=new LibraryBoardPresentation();
  const names=new LibraryNames({maximumUtf16Units:80,trimCodePoints:[32,133],ordinalUpperPairs:[[97,65]]});
  library.bindTypedRecords(root,new LibraryClient(values,'Note'),{},saved,rail,names);
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{
    library:root,client:new LibraryClient(values),noteLibraryOpener:{},boardPresentation:library,
    boardNavigation:library,workspace:{isConnected:true},names,savedId:saved,epoch:1,librarySession:1,rotation:{},
    buttons(){},cancelLibraryHover(){},closeLibraryContext(){},clearDrag(){},markNameError(){},
  });
  Object.defineProperty(panel,'view',{get:()=>library.view});
  const records=panel.recordRotations=Object.assign(Object.create(LibraryRecordRotations.prototype),
    {owner:panel,workspace:panel.workspace,epoch:1,section:'boards'});
  library.recovery=panel.getLibraryRecovery();
  library.savedDrag=records.savedDrag=new LibrarySavedDrag(records);
  library.savedDrag.install();
  installLibrarySurfaceActions(root,action=>panel.runSurfaceAction(action));
  library.confirmLibraryReview=()=>globalThis.confirm?.()===true;
  library.client.confirmOwnedChange=()=>globalThis.confirm?.()===true;
  rail.activate(library.railSource);
  return library;
}

for(const stale of [false,true])test('Note category drag verifies the destination before a shared reorder — '+(stale?'stale':'current'),()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set()),panel=library.savedDrag.owner;
  const token={collection_id:collection,nonce,sequence:'1'},writes=[];
  let generation='1',order=[board,nonce,saved],reviews=0;
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  const hass={connection:{connected:true},user:{id:'typed-category'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload),model={product:'Note',generation,policy_revision:'1'};
    if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{},
      ...(request.category_permissions?{manage_categories:true}:{})});
    const categories={...model,counts:{active:'0',deleted:'0'},next_cursor:null,
      entries:order.map(id=>({id,name:id===saved?'Saved':id,revision:'1',active_count:'0',category_id:null}))};
    if(request.op==='items')return packet({...model,entries:[],next_cursor:null,category_page:categories});
    if(request.op==='categories'){
      assert.equal(request.product,'Note');reviews++;
      if(stale)categories.entries[0].revision='2';
      return packet(categories);
    }
    writes.push(request.op);
    assert.equal(request.command,'reorder_categories');assert.equal(request.product,undefined);
    assert.deepEqual(request.arguments.identities,[nonce,board,saved]);
    if(request.op==='prepare')return packet({confirmation_required:false,token});
    assert.equal(request.op,'execute');assert.deepEqual(request.token,token);
    generation='2';order=request.arguments.identities;
    return packet({generation,references:[],affected:null});
  }};
  panel.client.connect(hass);library.connect(hass,()=>null);
  await library.refresh('saved',saved);
  const category=id=>library.categoryRail.querySelectorAll('[data-category-id]').find(row=>row.dataset.categoryId===id);
  const gesture=dragBoard(library,category(nonce));
  assert.equal(gesture.accepts(category(saved)),false);
  assert.equal(gesture.accepts(category(board)),true);
  await gesture.drop(category(board));
  assert.equal(reviews,1);
  assert.deepEqual(writes,stale?[]:['prepare','execute']);
  assert.deepEqual(library.categoryProjection.entries.map(row=>row.id),order);
  assert.equal(library.reviewPage.generation,generation);
}));

for(const scenario of ['verified','lost create','move denied','create denied','stale after create','stale destination']){
  test('Note drop on Add category rechecks shared scope and each private row — '+scenario,()=>withRecordDom(async()=>{
    const root=recordNode(),nodes=new Map();
    root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
    const library=noteLibrary(root,new Set()),panel=library.savedDrag.owner;
    const destination='55555555-5555-4555-8555-555555555555',created={id:destination,name:'Family',revision:'1'};
    const token={collection_id:collection,nonce,sequence:'1'};
    const rows=[board,nonce].map(id=>({id,name:id,revision:'1',category_id:saved,is_original:false,
      can_delete:true,can_restore:false,can_purge:false,
      ownership:{owner_group:collection,creator_computer:'writer',private:true,lineage:id}}));
    const commands=[],lookups=[];
    let generation=1,createReceipt,verified=0;
    const packet=result=>({payload:JSON.stringify({version:2,result})});
    const hass={connection:{connected:true},user:{id:'typed-drag'},async callWS(wire){
      if(wire.action==='status')return {state:'ready',error:null,connected:true};
      const request=JSON.parse(wire.payload),model={product:'Note',generation:String(generation),policy_revision:'1'};
      if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{},
        ...(request.category_permissions?{manage_categories:scenario!=='create denied'}:{})});
      if(request.op==='items')return packet({...model,entries:rows.filter(row=>row.category_id===saved).map(row=>({...row})),next_cursor:null,
        category_page:!request.include_categories?undefined:{...model,counts:{active:'2',deleted:'0'},entries:[{id:saved,name:'Saved',revision:'1',active_count:String(rows.filter(row=>row.category_id===saved).length)},
          ...(createReceipt?[{...created,active_count:String(rows.filter(row=>row.category_id===destination).length)}]:[])],next_cursor:null}});
      if(request.op==='get_boards'){
        verified++;
        const reply=moveMetadata(request,rows);
        if(scenario==='move denied')reply.entries[1].can_move=false;
        if(scenario==='stale after create'&&createReceipt)reply.entries[1].revision='2';
        return packet(reply);
      }
      if(request.op==='prepare'){
        assert.equal(request.command,'add_category');assert.equal(request.product,undefined);
        return packet({confirmation_required:false,token});
      }
      if(request.op==='execute'){
        commands.push(request.command);assert.deepEqual(request.token,token);
        createReceipt={generation:String(++generation),references:[[destination,'1']],affected:null};
        if(scenario==='lost create')throw Error('lost after commit');
        return packet(createReceipt);
      }
      if(request.op==='reconcile'){lookups.push(request.token);return packet(createReceipt);}
      if(request.op==='get_category'){assert.equal(request.identity,destination);return packet(scenario==='stale destination'?{...created,revision:'2'}:created);}
      assert.equal(request.op,'direct');assert.equal(request.product,'Note');
      assert.equal(request.generation,String(generation));assert.equal(request.arguments.category_id,destination);
      commands.push(request.command);const row=rows.find(item=>item.id===request.arguments.identity);
      row.category_id=destination;row.revision='2';
      return packet({generation:String(++generation),references:[[row.id,row.revision]],affected:null});
    }};
    panel.client.connect(hass);
    library.connect(hass,()=>null);
    await library.refresh('saved',saved);
    await library.selectAllRecordBoards();
    assert.equal(library.selected.size,2);
    rotationCategoryCreation(panel.rotation).name=async()=>'Family';
    const add=recordNode('button');add.dataset.addCategory='';
    const gesture=dragBoard(library,library.rowBindings.get(board).row);
    assert.equal(gesture.accepts(add),true);
    await gesture.drop(add);
    if(scenario==='stale after create')assert.equal(verified,3);
    if(scenario==='move denied')assert.equal(verified,1);
    if(scenario==='create denied'||scenario==='stale destination')assert.equal(verified,2);
    if(scenario==='lost create'){
      assert.equal(panel.client.unresolved,true);
      const reopened=new LibraryClient(new Set());reopened.connect(hass);
      await reopened.status();await reopened.ownedPolicy();
      assert.equal((await reopened.reconcile()).status,'committed');
      assert.deepEqual(lookups,[token]);
    }
    if(scenario==='verified'){
      assert.equal(verified,3);
      assert.equal(library.rowBindings.size,0);
      assert.equal(library.categoryProjection.entries.find(entry=>entry.id===destination).active_count,'2');
    }
    assert.deepEqual(commands,scenario.endsWith('denied')?[]:scenario==='verified'?['add_category','move','move']:['add_category']);
  }));
}

for(const scenario of ['complete','lost reply','partially loaded','diagnostic reply','restore','restore lost reply','restore invalid delta','restore policy loss','purge','purge lost reply','delete rotation fallback','short','short denied','cancel delete','purge cancel','purge stale','delete 64','delete 65','delete 137','delete 137 lost reply']){
  const count=scenario.startsWith('short')?2:Number(scenario.split(' ')[1])||73;
  test(`Note settles a ${count}-record selection in bounded writes (${scenario})`,()=>withRecordDom(async()=>{
    const restoring=scenario.startsWith('restore'),purging=scenario.startsWith('purge'),fromDeleted=restoring||purging,
      diagnosticReply=scenario==='diagnostic reply',loseReply=scenario.includes('lost reply')||diagnosticReply,
      partial=scenario==='partially loaded',policyLoss=scenario==='restore policy loss';
    const command=purging?'purge_selected':restoring?'restore_selected':'delete_selected';
    const invalidDelta=scenario==='restore invalid delta',prunesRotation=scenario==='delete rotation fallback';
    const root=recordNode(),nodes=new Map();
    root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
    const library=noteLibrary(root,new Set());
    const retained=['complete','restore','purge','short','short denied'].includes(scenario)?2:0;
    const rows=Array.from({length:partial?105:count+retained},(_,index)=>({
      id:`11111111-4444-4444-8444-${String(index).padStart(12,'0')}`,
      name:diagnosticReply?`Codex Note Move 20261209 ${String(index+1).padStart(3,'0')}`:`Board ${index}`,
      revision:'1',category_id:saved,is_original:false,can_delete:!fromDeleted,can_restore:fromDeleted,can_purge:purging,
      ...(fromDeleted?{deleted_utc:'2026-12-01T00:00:00Z'}:{}),
    }));
    let generation=1,receipt,visible=[...rows],prepares=0;
    if(scenario==='short denied')rows[1].can_delete=false;
    const sent=[], reads=[];let lookups=0,categoryReads=0;
    const packet=result=>({payload:JSON.stringify({version:2,result})});
    const panel=library.savedDrag.owner,dialog=panel.purge=recordNode('dialog'),parts=new Map();
    dialog.querySelector=selector=>{if(!parts.has(selector))parts.set(selector,recordNode());return parts.get(selector);};
    let shown=0;
    panel.show=element=>{assert.equal(element,dialog);dialog.open=true;shown++;};
    dialog.close=()=>{
      dialog.open=false;
      queueMicrotask(()=>library.recovery.retireReview());
    };
    library.client.confirmOwnedChange=createOwnedLibraryConsent(library.client,{
      sequence:()=>panel.bulkSequence,
      boardName:id=>rows.find(row=>row.id===id)?.name,
      confirmPurge:()=>assert.fail('Do not request consent per chunk'),
    });
    async function selectAction(){
      await root.querySelector('[data-'+command.replace('_','-')+']').onclick();
      if(restoring||scenario==='short denied'){assert.equal(shown,0);return;}
      assert.equal(shown,1);assert.equal(prepares,0);assert.equal(sent.length,0);
      const names=dialog.querySelector('[data-recovery-items]').children.map(row=>row.textContent);
      assert.deepEqual(names,rows.slice(0,count).map(row=>row.name));
      assert.ok(Object.isFrozen(panel.bulkCapture.entries[0]));
      if(scenario.includes('cancel'))dialog.close();
      if(scenario==='purge stale'){generation++;visible[0]={...visible[0],revision:'2'};}
      await library.recovery.submitBulkSelection(command);
      assert.equal(shown,1);
    }
    library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
      if(wire.action==='status')return {state:'ready',error:null,connected:true};
      const request=JSON.parse(wire.payload),model={product:'Note',generation:String(generation),
        policy_revision:policyLoss&&sent.length?'2':'1'};
      if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
      if(request.op==='categories'){
        categoryReads++;
        const active=String(purging?0:restoring?rows.length-visible.length:visible.length),
          deleted=String(fromDeleted?visible.length:rows.length-visible.length);
        return packet({...model,counts:{active,deleted},entries:[{id:saved,name:'Saved',active_count:active,deleted_count:deleted}]});
      }
      if(request.op==='items'){
        reads.push(request);
        const start=Number(request.cursor?.position??0),limit=request.limit,rows=visible.slice(start,start+limit);
        return packet({...model,entries:rows,next_cursor:start+limit<visible.length
          ?noteCursor(model.generation,'items-recent',request.category_id,request.trashed,start+limit,rows.at(-1).id):null});
      }
      if(request.op==='prepare'){
        prepares++;
        assert.deepEqual(request.arguments.revisions,request.arguments.identities.map(id=>visible.find(row=>row.id===id).revision));
        return packet({token:{collection_id:collection,sequence:String(generation),nonce},confirmation_required:purging||scenario.startsWith('delete ')});
      }
      if(request.op==='reconcile'){lookups++;return packet(receipt);}
      assert.equal(request.op,'execute');
      const identities=request.arguments.identities;
      assert.deepEqual(request.arguments.revisions,identities.map(id=>visible.find(row=>row.id===id).revision));
      assert.equal(library.rowBindings.size,visible.length-(partial?9:0));
      assert.equal(library.categoryProjection.counts[fromDeleted?'deleted':'active'],String(visible.length));
      sent.push(identities);
      const base=String(generation),before=new Map(visible.map(row=>[row.id,row]));
      visible=visible.filter(row=>!identities.includes(row.id));
      receipt={generation:String(++generation),references:[],affected:identities.length};
      if(loseReply&&!diagnosticReply&&sent.length===2)throw Error('lost response');
      assert.equal(request.delta,1);
      const entries=purging?[]:identities.map((id,position)=>restoring
        ?{id,position,category_id:saved,name:before.get(id).name,device_type:'Note',is_original:false,trashed:false,
          revision:invalidDelta?'40':'2'}
        :{id,position,revision:'2',deleted_utc:'2026-12-01T00:00:00Z'});
      return packet({...receipt,delta:{format:1,collection,policy_revision:'1',base_generation:base,
        generation:receipt.generation,category_order:null,entries,
        ...(purging?{removed:identities.map(id=>[id,before.get(id).revision])}:{}),
        ...(prunesRotation?{rotations:[{revision:'2'}]}:{})}});
    }},()=>null);
    await library.refresh(fromDeleted?'deleted':'saved',saved);
    assert.equal(library.rowBindings.size,Math.min(rows.length,32));
    if(partial){
      await library.continuousBoards.load();
      await library.continuousBoards.load();
      assert.equal(library.rowBindings.size,96);
    }else await library.selectAllRecordBoards();
    const unaffected=retained?library.rowBindings.get(rows.at(-1).id).row:null;
    if(retained||partial)library.selected=new Set(rows.slice(0,count).map(row=>row.id));
    assert.equal(library.selected.size,count);
    if(diagnosticReply){
      const location=Object.getOwnPropertyDescriptor(globalThis,'location');
      Object.defineProperty(globalThis,'location',{configurable:true,value:{search:'?vestahome_timing=1&vestahome_bulk_diagnostic=1'}});
      try{
        const panel={client:{hass:{user:{is_admin:true}}},library:root,
          get bulkSequence(){return library.savedDrag.owner.bulkSequence;},
          noteLibraryOpener:true,boardPresentation:library,librarySession:1,
          syncSaveAvailability(){},syncBoardCategoryControls(){},tabNavigation:{sync(){}}};
        root.open=true;
        LibraryPanel.prototype.buttons.call(panel);
        const diagnostic=panel.bulkDiagnostic;
        assert.equal(diagnostic.root.hidden,false);
        diagnostic.arm.click();
        await selectAction();
        assert.equal(diagnostic.armed,false);
        assert.match(diagnostic.status.textContent,/Second batch reply discarded/);
      }finally{
        if(location)Object.defineProperty(globalThis,'location',location);
        else delete globalThis.location;
      }
    }else{
      const before=categoryReads,beforeRows=reads.length;
      await selectAction();
      if(scenario.includes('cancel')||scenario==='purge stale'){
        assert.equal(prepares,0);assert.equal(sent.length,0);assert.equal(library.client.unresolved,false);
        return;
      }
      if(!partial)assert.equal(categoryReads-before,invalidDelta||prunesRotation?2:0);
      if(retained)assert.equal(reads.length,beforeRows);
    }
    if(scenario==='short denied'){
      assert.equal(prepares,0);
      assert.equal(sent.length,0);
      assert.equal(library.rowBindings.size,rows.length);
      assert.equal(library.client.unresolved,false);
      return;
    }
    if(policyLoss){
      assert.deepEqual(sent.map(batch=>batch.length),[64]);
      assert.equal(library.reviewPage,null);
      assert.equal(library.rowBindings.size,0);
      assert.equal(library.client.unresolved,false);
      return;
    }
    const submitted=loseReply?Math.min(128,count):count;
    assert.deepEqual(sent.map(batch=>batch.length),Array.from({length:Math.ceil(submitted/64)},(_,i)=>Math.min(64,submitted-i*64)));
    assert.deepEqual(sent.flat(),rows.slice(0,submitted).map(row=>row.id));
    if(!partial)assert.deepEqual(reads.filter(read=>read.include_permissions).map(read=>read.limit),Array(Math.ceil(count/64)).fill(64));
    assert.equal(library.client.unresolved,loseReply);
    if(loseReply){
      assert.equal(library.rowBindings.size,count-64);
      await library.change('reconcile');
    }
    assert.equal(library.rowBindings.size,partial?32:retained+count-submitted);
    if(unaffected)assert.equal(library.rowBindings.get(rows.at(-1).id).row,unaffected);
    assert.equal(sent.length,Math.ceil(submitted/64));
    assert.equal(lookups,loseReply?1:0);
  }));
}

test('Note footer Load verifies the selected revision and retires a reply overtaken by a move',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map(),loaded=[];
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set());
  const entry={id:board,revision:'1',category_id:saved,device_type:'Note',trashed:false,message:{bits:[]}};
  const row=recordNode(),binding={row,record:entry,epoch:library.epoch};
  library.previewRecord=entry;library.rowBindings=new Map([[board,binding]]);
  library.selected=new Set([board]);library.reviewPage={generation:'1',collection,revision:'1'};
  library.load=message=>loaded.push(message);
  let verify,pointReads=0,policyRevision='1';
  library.client.get=()=>{pointReads++;return new Promise(resolve=>verify=resolve);};
  library.client.ownedPolicy=async()=>({collection,generation:'1',policy_revision:policyRevision});

  const overtaken=library.loadSelected();
  library.rowBindings.set(board,{...binding,record:{...entry,revision:'2'}});
  verify(entry);
  await overtaken;
  assert.deepEqual(loaded,[]);

  library.rowBindings.set(board,binding);
  const revoked=library.loadSelected();
  policyRevision='2';
  verify(entry);
  await revoked;
  assert.deepEqual(loaded,[]);

  policyRevision='1';
  const admitted=library.loadSelected();
  verify(entry);
  await admitted;
  assert.deepEqual(loaded,[entry.message]);
  assert.equal(pointReads,3);
}));

test('A manual Note refresh keeps the authorized Board row while the same page is held',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set(['Blank']));
  const item={id:board,name:'Saved Note',revision:'1',category_id:saved};
  const model={product:'Note',generation:'1',policy_revision:'1'};
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  let hold=false,unavailable=false,itemReads=0,frameReads=0;
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload);
    if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
    if(request.op==='categories')return packet({...model,entries:[{id:saved,name:'Saved',active_count:'1'}],
      counts:{active:'1',deleted:'0'}});
    if(request.op==='get'){
      frameReads++;
      return packet({...item,device_type:'Note',trashed:false,message:{version:1,rows:3,columns:15,
        bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
    }
    assert.equal(request.op,'items');
    itemReads++;
    if(unavailable)throw Object.assign(new Error('Synthetic read failure'),{code:'library_unavailable'});
    if(hold){entered.resolve();await release.promise;}
    return packet({...model,entries:[item],next_cursor:null});
  }},()=>null);
  await library.refresh('saved',saved);
  const host=root.querySelector('[data-items]'),{row,preview}=library.rowBindings.get(board);
  hold=true;
  const refreshing=library.refreshVisibleBoards();
  await entered.promise;
  try{
    assert.equal(host.children[0],row);
    assert.equal(preview.disabled,false);
    assert.equal(library.canEdit(library.epoch),false);
    library.handleKey({target:preview,key:'Home',preventDefault(){}});
    assert.equal(preview.focused,true);
    assert.equal(preview.getAttribute('aria-pressed'),'true');
    host.scrollTop=47;
    await library.activateRow('edit',row,item,library.epoch);
    assert.equal(library.rename,null);
    assert.equal(frameReads,0);
  }finally{release.resolve();}
  await refreshing;
  assert.equal(host.children[0],row);
  assert.equal(host.scrollTop,47);
  assert.ok(library.selected.has(board));
  await library.selectedPreviews.sync();
  assert.equal(frameReads,1);
  unavailable=true;
  await library.refreshVisibleBoards();
  assert.equal(host.children[0],row);
  assert.equal(library.reviewPage,null);
  const readsBeforePolicyChange=itemReads;
  unavailable=false;
  model.policy_revision='2';
  await library.refreshVisibleBoards();
  assert.equal(host.children.length,0);
  assert.equal(library.reviewPage,null);
  assert.equal(itemReads,readsBeforePolicyChange,'Retire the old scope before requesting replacement rows');
  await library.refreshVisibleBoards();
  assert.equal(host.children.length,1);
  assert.notEqual(host.children[0],row);
  assert.equal(library.reviewPage.revision,'2');
  const readsBeforeNavigation=itemReads;
  model.policy_revision='3';
  await library.refresh('saved','');
  assert.equal(library.categoryProjection,null);
  assert.equal(itemReads,readsBeforeNavigation,'Retire the displayed rail before reading the new category');
}));

test('Add category follows settled Board reads across Note tabs, refresh and lost authority',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.open=true;
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set()),add=root.querySelector('[data-add-category]');
  const categoryCreate=recordNode('dialog'),input=recordNode('input');
  input.dataset.categoryName='';categoryCreate.append(input);
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{
    library:root,librarySession:1,noteLibraryOpener:recordNode(),boardPresentation:library,
    client:{unresolved:false},categoryCreate,categoryEdit:recordNode('dialog'),categoryDelete:recordNode('dialog'),
    show:dialog=>dialog.showModal(),
  });
  library.presentationChanged=()=>panel.syncBoardCategoryControls();
  add.onclick=()=>panel.openAddCategory();
  let revision='1';
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload),model={product:'Note',generation:'1',policy_revision:revision};
    if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
    assert.equal(request.op,'items');
    return packet({...model,entries:[],next_cursor:null,category_page:{...model,counts:{active:'0',deleted:'0'},
      entries:[{id:saved,name:'Saved',active_count:'0',deleted_count:'0'}],next_cursor:null}});
  }},()=>null);
  library.presentationChanged();
  for(const view of ['boards','saved','saved','boards']){
    panel.view=view;
    const read=library.refresh(view);
    assert.equal(add.disabled,true,'while reading '+view);
    add.click();
    assert.ok(!categoryCreate.open);
    await read;
    assert.ok(library.reviewPage);
    assert.equal(add.disabled,false,'after loading '+view);
    add.click();
    assert.equal(categoryCreate.open,true);
    assert.equal(panel.categoryCreationScope.page,library.reviewPage);
    categoryCreate.close();
  }
  revision='2';
  await library.refresh('boards');
  assert.equal(library.reviewPage,null);
  assert.equal(add.disabled,true);
}));

test('Note category navigation paints rows and counts from the shared Board observation',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map(),calls=[];
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set());
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  let generation='1',revision='1';
  const row={id:board,name:'Note in second category',revision:'1',category_id:nonce};
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload);calls.push(request);
    const model={product:'Note',generation,policy_revision:revision};
    if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{},observation_version:1});
    assert.equal(request.op,'items');
    const category_page={...model,counts:{active:'1',deleted:'0'},entries:[
      {id:saved,name:'Saved',active_count:'0',deleted_count:'0'},
      {id:nonce,name:'Second',active_count:'1',deleted_count:'0'},
    ]};
    return packet({...model,entries:request.category_id===nonce?[row]:[],category_page,next_cursor:null,
      ...(request.observation?{observation:{collection,policy_revision:revision}}:{})});
  }},()=>null);
  await library.refresh('saved',saved);
  calls.length=0;
  generation='2';
  await library.refresh('saved',nonce);
  assert.deepEqual(calls.map(({op})=>op),['items']);
  assert.deepEqual(calls[0].observation,{collection,policy_revision:'1'});
  assert.equal(library.rowBindings.get(board).record.name,row.name);
  assert.equal(library.categoryProjection.generation,'2');
  revision='2';
  await library.refresh('saved',saved);
  assert.equal(library.rowBindings.size,0);
  assert.equal(library.categoryProjection,null);
}));

test('A stale Note preview refreshes its current metadata once and paints only the new revision',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set(['Blank']));
  const row={id:board,name:'Saved Note',revision:'1',category_id:saved};
  let generation='1',itemReads=0,pointReads=0;
  const painted=Promise.withResolvers();
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload),model={product:'Note',generation,policy_revision:'1'};
    if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
    if(request.op==='categories')return packet({...model,entries:[{id:saved,name:'Saved',active_count:'1'}],
      counts:{active:'1',deleted:'0'}});
    if(request.op==='items'){itemReads++;return packet({...model,entries:[{...row}],next_cursor:null});}
    assert.equal(request.op,'get');
    if(++pointReads===1){generation='2';row.revision='2';}
    return packet({...row,device_type:'Note',trashed:false,message:{version:1,rows:3,columns:15,
      bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
  }},()=>null);
  library.paintPreview=painted.resolve;
  await library.refresh('saved',saved);
  await library.selectRow({...row},library.epoch);
  assert.equal((await painted.promise).revision,'2');
  assert.equal(library.rowBindings.get(board).record.revision,'2');
  assert.equal(pointReads,2);
  assert.equal(itemReads,2);
  assert.equal(library.readFailed,false);
}));

for(const hover of [false,true])test('A held Note '+(hover?'tooltip':'selection')+
  ' cannot paint after its display authority changes',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set(['Blank']));
  const row={id:board,name:'Saved Note',revision:'1',category_id:saved};
  const entered=Promise.withResolvers(),release=Promise.withResolvers(),paints=[];
  let revision='1',pointReads=0;
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload),model={product:'Note',generation:'1',policy_revision:revision};
    if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
    if(request.op==='categories')return packet({...model,entries:[{id:saved,name:'Saved',active_count:'1'}],
      counts:{active:'1',deleted:'0'}});
    if(request.op==='items')return packet({...model,entries:[row],next_cursor:null});
    assert.equal(request.op,'get');
    pointReads++;
    entered.resolve();
    await release.promise;
    return packet({...row,device_type:'Note',trashed:false,message:{version:1,rows:3,columns:15,
      bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
  }},()=>null);
  library.paintPreview=frame=>paints.push(frame);
  await library.refresh('saved',saved);
  const rendered=library.rowBindings.get(board).row;
  const owner=hover?library.captureHover(rendered.querySelector('[data-record-list-choice]'),rendered):null;
  const selection=hover?assert.rejects(owner.readVerified(()=>library.canPreviewHover(owner)),{code:'connected_unauthorized'})
    :library.selectRow(row,library.epoch);
  await entered.promise;
  revision='2';
  release.resolve();
  await selection;
  assert.equal(pointReads,1);
  assert.deepEqual(paints,[]);
  assert.equal(library.categoryProjection===null,!hover);
  assert.equal(library.rowBindings.size,hover?1:0);
}));

test('Note peer rename retains the selection and continuation while an old frame is held',t=>withRecordDom(async()=>{
  const trace=timing(t,true,false);
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set(['Blank']));
  const item={id:board,name:'Before rename',revision:'1',category_id:saved};
  let after={...item,name:'After rename',revision:'2'};
  const anchor=noteCursor('1','items-recent',saved,false,1,board);
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  const calls=[],paints=[];
  let generation='1',rotationFloor='1';
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload);calls.push(request.op);
    const metadata={product:'Note',generation,policy_revision:'1'};
    const packet=result=>({payload:JSON.stringify({version:2,result})});
    if(request.op==='policy')return packet({...metadata,collection,group:null,role:null,aliases:{},
      move_floors:{notes:generation,note_renames:'1',note_rotations:rotationFloor}});
    if(request.op==='categories')return packet({...metadata,entries:[{id:saved,name:'Saved',active_count:'2'}],
      counts:{active:'2',deleted:'0'}});
    if(request.op==='items')return packet({...metadata,entries:[generation==='1'?item:after],next_cursor:{...anchor,generation}});
    assert.equal(request.op,'library_peer_delta');
    return packet({delta:{...metadata,format:1,collection,base_generation:request.base_generation,category_order:null,
      entries:[],board_renames:[{...after,trashed:false}]}});
  }},()=>null);
  library.readPreview=async row=>{
    if(row.revision==='1'){entered.resolve();await release.promise;}
    return {...row,device_type:'Note',trashed:false};
  };
  library.paintPreview=row=>paints.push(row.revision);
  await library.refresh('saved',saved);
  const old=library.selectRow(item,library.epoch);
  await entered.promise;
  try{
    const start=calls.length;
    generation='2';
    rotationFloor='2';
    await library.refreshObserved();
    assert.deepEqual(calls.slice(start),['policy','library_peer_delta']);
    assert.equal(library.visibleEntries()[0].name,'After rename');
    assert.equal(library.categoryProjection.entries[0].active_count,'2');
    assert.deepEqual(library.cursor,{...anchor,generation:'2'});
    assert.deepEqual([...library.selected],[board]);
  }finally{release.resolve();}
  await old;
  await library.selectedPreviews.sync();
  assert.deepEqual(paints,['2']);
  assert.deepEqual(trace.rows().map(row=>[row.operation,row.product,row.kind,row.outcome].join('/')).sort(),[
    'peerRefresh/Note/boards/ready','preview/Note/boards/ready','preview/Note/boards/superseded'
  ]);
  library.client.mutate=async()=>{
    generation='3';
    rotationFloor='3';
    after={...after,name:'Local rename',revision:'3'};
    return {status:'committed',generation,references:[{id:board,revision:'3'}]};
  };
  const start=calls.length;
  await library.change('rename',{identity:board,revision:'2',name:'Local rename'},'2');
  assert.ok(calls.slice(start).includes('items'),'A missing local delta re-reads the bounded list.');
  assert.equal(calls.slice(start).includes('library_peer_delta'),false);
  assert.equal(library.visibleEntries()[0].name,'Local rename');
  assert.deepEqual(library.cursor,{...anchor,generation:'3'});
  await library.selectedPreviews.sync();
  const quietStart=calls.length,retained=library.rowBindings.get(board).row;
  generation='4';
  await library.refreshObserved();
  assert.deepEqual(calls.slice(quietStart),['policy']);
  assert.equal(library.rowBindings.get(board).row,retained);
  assert.deepEqual(library.cursor,{...anchor,generation:'4'});
  assert.deepEqual([...library.selected],[board]);
}));

test('Note peer moves apply compact membership and counts, with a scoped read for an incoming row',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map(),calls=[];
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set());
  const destination='55555555-5555-4555-8555-555555555555';
  const rows=[{id:board,name:'Moves',revision:'1',category_id:saved},
    {id:nonce,name:'Stays',revision:'1',category_id:saved}];
  let generation='1',revision='1',holdCategories=null;
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload);
    calls.push(request);
    const model={product:'Note',generation,policy_revision:revision};
    const folderCounts=Object.fromEntries([saved,destination].map(category=>[category,String(rows.filter(row=>row.category_id===category).length)]));
    if(request.op==='policy')return packet({collection,generation,policy_revision:revision,group:null,role:null,aliases:{},move_floors:{notes:'1'}});
    if(request.op==='categories'){
      if(holdCategories){holdCategories.started.resolve();await holdCategories.release.promise;}
      return packet({...model,counts:{active:'2',deleted:'0'},entries:[
        {id:saved,name:'Saved',active_count:folderCounts[saved],deleted_count:'0'},
        {id:destination,name:'Destination',active_count:folderCounts[destination],deleted_count:'0'},
      ],next_cursor:null});
    }
    if(request.op==='items')return packet({...model,entries:rows.filter(row=>!request.category_id||row.category_id===request.category_id).map(row=>({...row})),next_cursor:null});
    assert.equal(request.op,'library_peer_delta');
    assert.equal(request.product,'Note');
    assert.equal(request.compact_moves,true);
    return packet({delta:{...model,format:1,collection,base_generation:request.base_generation,entries:[],category_order:null,
      active_counts:{active:'2',saved_active:folderCounts[saved],entries:folderCounts},
      moves:{kind:'boards',rows:[{id:board,category_id:rows[0].category_id,revision:rows[0].revision}]}}});
  }},()=>null);
  await library.refresh('saved',saved);
  const unchanged=library.rowBindings.get(nonce).row;
  const requestStart=calls.length;
  generation='2';rows[0]={...rows[0],category_id:destination,revision:'2'};
  await library.refreshObserved();
  assert.deepEqual(calls.slice(requestStart).map(request=>request.op),['policy','library_peer_delta']);
  assert.equal(library.rowBindings.get(nonce).row,unchanged);
  assert.equal(library.rowBindings.has(board),false);
  assert.equal(library.categoryProjection.entries.find(row=>row.id===saved).active_count,'1');

  const incomingStart=calls.length;
  generation='3';rows[0]={...rows[0],category_id:saved,revision:'3'};
  await library.refreshObserved();
  const incoming=calls.slice(incomingStart);
  assert.deepEqual(incoming.map(request=>request.op),['policy','library_peer_delta','policy','items','categories']);
  assert.equal(incoming.find(request=>request.op==='items').category_id,saved);
  assert.equal(library.rowBindings.has(board),true);
  assert.equal(library.rowBindings.get(nonce).row,unchanged);

  await library.refresh('saved','');
  const cursor=noteCursor('3','items-recent',null,false,2,nonce);
  library.cursor=cursor;
  const allStart=calls.length;
  generation='4';rows[0]={...rows[0],category_id:destination,revision:'4'};
  await library.refreshObserved();
  assert.deepEqual(calls.slice(allStart).map(request=>request.op),['policy','library_peer_delta']);
  assert.deepEqual(library.cursor,{...cursor,generation:'4'});
  assert.equal(library.rowBindings.get(board).record.category_id,destination);

  await library.refresh('saved',destination);
  library.cursor=noteCursor('4','items-recent',destination,false,2,nonce);
  const partialStart=calls.length;
  generation='5';rows[0]={...rows[0],category_id:saved,revision:'5'};
  await library.refreshObserved();
  assert.deepEqual(calls.slice(partialStart).map(request=>request.op),['policy','library_peer_delta','policy','items','categories']);
  assert.equal(library.rowBindings.has(board),false);

  revision='2';
  holdCategories={started:Promise.withResolvers(),release:Promise.withResolvers()};
  const refresh=library.refreshObserved();
  await holdCategories.started.promise;
  assert.equal(library.rowBindings.size,0,'Old-authority rows must retire before the fallback read finishes.');
  holdCategories.release.resolve();
  await refresh;
  assert.equal(library.reviewPage.revision,'2');
}));

test('Note navigation publishes paged categories and rows while an outgoing preview is held',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const library=noteLibrary(root,new Set(['Blank']));
  const first={id:saved,name:'First page',active_count:'1',deleted_count:'0'};
  const second={id:nonce,name:'Second page',active_count:'0',deleted_count:'1'};
  const row={id:board,name:'Note',revision:'1',category_id:saved};
  const payload=result=>({payload:JSON.stringify({version:2,result})});
  const metadata={product:'Note',generation:'1',policy_revision:'1'};
  const categoryReads=[];
  let releasePreview, previewDispatched;
  const held=new Promise(resolve=>{releasePreview=resolve;});
  const dispatched=new Promise(resolve=>{previewDispatched=resolve;});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const q=JSON.parse(wire.payload);
    if(q.op==='policy')return payload({collection,generation:'1',policy_revision:'1',group:null,role:null,aliases:{}});
    if(q.op==='categories'){
      categoryReads.push(q.cursor);
      return payload({...metadata,entries:q.cursor?[second]:[first],counts:{active:'1',deleted:'1'},
        next_cursor:q.cursor?null:noteCursor(metadata.generation,'categories',null,false,1,first.id)});
    }
    if(q.op==='items')return payload({...metadata,
      entries:[{...row,category_id:q.category_id??row.category_id,trashed:q.trashed}],next_cursor:null});
    assert.equal(q.op,'get');previewDispatched();await held;
    return payload({...row,device_type:'Note',trashed:false,message:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
  }},()=>null);
  await library.refresh('saved');
  const savedRow=library.rowBindings.get(board).row;
  const hover=library.captureHover(savedRow.querySelector('[data-record-list-choice]'),savedRow);
  assert.ok(hover);
  const oldPreview=library.preview(row,library.epoch);
  await dispatched;
  await library.refresh('deleted',second.id);
  assert.equal(library.canPreviewHover(hover),false);
  assert.equal(root.querySelector('[data-items]').children.length,1);
  assert.equal(library.categoryRail.querySelector('[aria-pressed="true"]').dataset.categoryId,second.id);
  const cursor=noteCursor(metadata.generation,'categories',null,false,1,saved);
  assert.deepEqual(categoryReads,[null,cursor,null,cursor]);
  assert.equal(library.completePage,true);
  releasePreview();await oldPreview;
  assert.equal(root.querySelector('[data-detail]').children.length,0);
}));

for(const mode of ['current','stale','collapsed','denied'])test(`Note gallery Board batch: ${mode}`,()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map(),painted=[],reads=[];
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const library=noteLibrary(root,new Set(['Blank']));
  const held=Promise.withResolvers(),dispatched=Promise.withResolvers();
  const metadata={product:'Note',generation:'1',policy_revision:'1'};
  const rows=[board,nonce,saved].map((id,index)=>({id,name:'Note '+index,revision:'1'}));
  const frames=rows.map(row=>({...row,device_type:'Note',trashed:false,message:{version:1,rows:3,columns:15,
    bits:Array.from({length:3},()=>Array(15).fill('Blank'))}}));
  const payload=result=>({payload:JSON.stringify({version:2,result})});
  let navigation=1;
  library.sourceNavigation=()=>navigation;
  library.thumbnail=(button,item)=>{if(item.message)painted.push([button,item.id]);return {button};};
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload);
    reads.push(request.op);
    if(request.op==='policy')return payload({...metadata,collection,group:null,role:null,aliases:{}});
    if(request.op==='categories')return payload({...metadata,entries:[],counts:{active:'3',deleted:'0'}});
    if(request.op==='items')return payload({...metadata,entries:rows,next_cursor:null});
    if(request.op==='get')return payload(frames.find(row=>row.id===request.identity));
    assert.equal(request.op,'get_boards');
    assert.equal(request.product,'Note');
    assert.equal(request.generation,'1');
    assert.equal(request.presentation,true);
    assert.deepEqual(request.identities,rows.map(row=>row.id));
    dispatched.resolve();await held.promise;
    if(mode==='denied')throw Object.assign(new Error('Denied'),{code:'unauthorized'});
    return payload({generation:mode==='stale'?'2':'1',entries:frames});
  }},()=>null);
  await library.refresh('boards');
  await dispatched.promise;
  const bindings=[...library.rowBindings.values()];
  const tiles=bindings.map(binding=>binding.row);
  assert.equal(tiles.length,3);
  assert.equal(painted.length,0);
  const completed=Promise.allSettled(bindings.map(binding=>binding.read.task));
  if(mode==='collapsed')navigation=null;
  held.resolve();
  await completed;
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(reads.filter(op=>op==='get_boards').length,1);
  assert.equal(reads.filter(op=>op==='get').length,mode==='stale'?3:0);
  if(mode==='current'||mode==='stale'){
    assert.deepEqual(painted,tiles.map((tile,index)=>[tile,rows[index].id]));
    assert.ok(bindings.every(binding=>library.hasVerifiedPreview(binding.record.id)));
  }else{
    assert.deepEqual(painted,[]);
    if(mode==='denied')assert.equal(library.rowBindings.size,0);
  }
}));

test('Note gallery paints the shared thumbnail slots and retires held frames when navigating to Saved',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map(),painted=[];
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const library=noteLibrary(root,new Set(['Blank']));
  library.thumbnail=(button,item)=>{
    painted.push([button,item.id,Boolean(item.message)]);
    return {button};
  };
  const held=Promise.withResolvers(),dispatched=Promise.withResolvers();
  const metadata={product:'Note',generation:'1',policy_revision:'1'};
  const payload=result=>({payload:JSON.stringify({version:2,result})});
  const row={id:board,name:'Note in Gallery',revision:'1'};
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload);
    if(request.op==='policy')return payload({...metadata,collection,group:null,role:null,aliases:{}});
    if(request.op==='categories')return payload({...metadata,entries:[],counts:{active:'1',deleted:'0'}});
    if(request.op==='items')return payload({...metadata,entries:[row],next_cursor:null});
    assert.equal(request.op,'get');
    dispatched.resolve();await held.promise;
    return payload({...row,device_type:'Note',trashed:false,message:{version:1,rows:3,columns:15,
      bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
  }},()=>null);
  await library.refresh('boards');
  const list=root.querySelector('[data-items]');
  assert.equal(list.className,'thumbnail-list');
  assert.equal(list.children.length,1);
  assert.equal(list.children[0],painted[0][0]);
  assert.deepEqual(painted.map(entry=>entry.slice(1)),[[board,false]]);
  await dispatched.promise;
  await library.refresh('saved');
  assert.equal(list.className,'');
  assert.equal(list.children[0].dataset.savedRow,board);
  held.resolve();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(painted.length,1);
  assert.equal(library.previewRecord,null);
}));

test('A transient Note Library refresh retries without another peer signal', {timeout:3000}, ()=>withRecordDom(async()=>{
  const root=recordNode(), subscribed=Promise.withResolvers(), completed=Promise.withResolvers();
  const nodes=new Map();
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const library=noteLibrary(root,new Set(['Blank']));
  let reads=0;
  library.observeVisibleRecords=async()=>{
    if(++reads===1)return false;
    completed.resolve();
    return true;
  };
  const connection={connected:true,async subscribeMessage(listener){
    subscribed.resolve(listener);
    return ()=>{};
  },async sendMessagePromise(){}};
  const hass={connection,user:{id:'test'}};
  library.connect(hass,()=>null,{hass,capabilities:{observation_version:1}},null,{observationScope:'note_library'});
  try{
    const announce=await subscribed.promise;
    announce({version:1,subscription:1,sequence:'1',scopes:['note_library']});
    await completed.promise;
    await library.watcher.drain();
    assert.equal(reads,2);
  }finally{library.watcher.cancel();}
}));

test('Note observation preserves selection, scroll and exact-revision previews until Library authority is lost',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const library=noteLibrary(root,new Set(['Blank']));
  const payload=result=>({payload:JSON.stringify({version:2,result})});
  const metadata={product:'Note',generation:'1',policy_revision:'1'};
  let allowed=true,revision='1',previewReads=0,overtaken=false;
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload);
    if(request.op==='policy')return payload({collection,generation:'1',policy_revision:allowed?'1':'2',group:null,role:null,aliases:{}});
    if(!allowed)throw Object.assign(new Error('denied'),{code:'connected_unauthorized'});
    if(request.op==='categories')return payload({...metadata,entries:[],counts:{active:'1',deleted:'0'}});
    if(request.op==='get'){
      previewReads++;
      return payload({id:board,device_type:'Note',trashed:false,revision,message:{version:1,rows:3,columns:15,
        bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
    }
    assert.equal(request.op,'items');
    if(overtaken){
      overtaken=false;
      return payload({...metadata,generation:'2',entries:[],next_cursor:null});
    }
    return payload({...metadata,entries:[{id:board,name:'Note',revision}],next_cursor:null});
  }},()=>null);
  await library.refresh('saved');
  const rows=root.querySelector('[data-items]');
  const originalRow=rows.children[0];
  const originalChoice=originalRow.querySelector('[data-record-list-choice]');
  await originalChoice.click();
  assert.equal(previewReads,1);
  const originalPreview=library.previewHost;
  await originalChoice.click();
  assert.equal(library.previewHost,originalPreview);
  assert.equal(previewReads,1);
  library.clearSelection();
  await originalChoice.click();
  assert.equal(previewReads,1,'Reselecting an admitted row must reuse its exact frame');
  const retainedPreview=library.previewHost;
  rows.scrollTop=43;
  overtaken=true;
  await library.refresh('saved','',null,true,true);
  assert.deepEqual([...library.selected],[board]);
  assert.equal(library.selectionAnchor,board);
  assert.equal(rows.scrollTop,43);
  assert.equal(rows.children[0],originalRow);
  assert.equal(rows.children[0].querySelector('[data-record-list-choice]'),originalChoice);
  assert.equal(originalChoice.disabled,false);
  assert.equal(previewReads,1);
  assert.equal(library.previewRecord.revision,'1');
  assert.equal(library.previewHost,retainedPreview);
  revision='2';
  await library.refresh('saved','',null,true,true);
  assert.equal(rows.children[0],originalRow);
  assert.equal(originalRow.querySelector('[data-record-list-choice]'),originalChoice);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(previewReads,2);
  assert.equal(library.previewRecord.revision,'2');
  assert.notEqual(library.previewHost,retainedPreview);
  allowed=false;
  library.clearPreview();
  await originalChoice.click();
  assert.equal(rows.children.length,0);
  assert.equal(library.categoryRail.children.length,0);
  assert.equal(library.previewRecord,null);
  assert.equal(root.querySelector('[data-delete-selected]').disabled,true);
}));

test('Note Saved uses shared keyboard navigation and retires category selection when focus leaves',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{
    if(!nodes.has(selector)){
      const node=recordNode();nodes.set(selector,node);root.append(node);
    }
    return nodes.get(selector);
  };
  const library=noteLibrary(root,new Set(['Blank']));
  const metadata={product:'Note',generation:'1',policy_revision:'1'};
  const entries=[{id:board,name:'First',revision:'1'},{id:nonce,name:'Second',revision:'1'}];
  const payload=result=>({payload:JSON.stringify({version:2,result})});
  let holdItems;
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const request=JSON.parse(wire.payload);
    if(request.op==='policy')return payload({...metadata,collection,group:null,role:null,aliases:{}});
    if(request.op==='categories')return payload({...metadata,entries:[],counts:{active:'2',deleted:'0'}});
    if(request.op==='items'){
      if(request.include_permissions&&holdItems)await holdItems();
      return payload({...metadata,entries:request.include_permissions
        ?entries.map(row=>({...row,is_original:false,can_delete:true,can_restore:false,can_purge:false})):entries,next_cursor:null});
    }
    assert.equal(request.op,'get');
    return payload({id:request.identity,device_type:'Note',trashed:false,revision:'1',message:{version:1,rows:3,columns:15,
      bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
  }},()=>null);
  await library.refresh('saved');
  const first=library.rowBindings.get(board).row.querySelector('[data-item]');
  const second=library.rowBindings.get(nonce).row.querySelector('[data-item]');
  const press=(target,key,modifiers)=>library.handleKey({target,key,...modifiers,preventDefault(){}});
  await press(first,'Home');
  assert.deepEqual([...library.selected],[board]);
  await press(first,'ArrowDown',{ctrlKey:true});
  assert.equal(second.focused,true);
  assert.deepEqual([...library.selected],[board]);
  await press(first,'ArrowDown',{shiftKey:true});
  assert.deepEqual([...library.selected],[board,nonce]);
  await library.selectRow(entries[1],library.epoch,{ctrlKey:true});
  assert.deepEqual([...library.selected],[board]);
  assert.equal(library.previewRecord?.id,board);
  await press(second,'ArrowUp');
  assert.deepEqual([...library.selected],[board]);
  const focusRoot={activeElement:first};
  root.querySelector('[data-items]').getRootNode=()=>focusRoot;
  const entered=Promise.withResolvers(),held=Promise.withResolvers();
  holdItems=()=>{entered.resolve();return held.promise;};
  const pending=press(first,'a',{ctrlKey:true});
  await entered.promise;
  focusRoot.activeElement=recordNode();
  held.resolve();
  await pending;
  assert.deepEqual([...library.selected],[board]);
  holdItems=null;
  focusRoot.activeElement=first;
  await press(first,'a',{ctrlKey:true});
  assert.deepEqual([...library.selected],[board,nonce]);
  assert.equal(library.previewRecord,null);
}));

test('Note Library handles stale rows, lost replies and an explicit review of a missing receipt',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Heart'))};
  let generation=1,revision=1,deleted=false,exists=false,outcome,loseDelete=true,receiptMissing=false;
  let loaded;
  const sent=[];
  const library=noteLibrary(root,new Set(['Heart']));
  const payload=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(request){
    if(request.action==='status')return {state:'ready',error:null,connected:true};
    const args=JSON.parse(request.payload);sent.push(args);
    if(args.op==='policy')return payload({collection,generation:String(generation),policy_revision:'1',group:null,role:null,aliases:{}});
    assert.equal(args.version,2);assert.equal(args.product,'Note');
    const counts={active:String(exists&&!deleted?1:0),deleted:String(exists&&deleted?1:0)};
    const entry=()=>({id:board,name:'Welcome Home',revision:String(revision),category_id:saved,device_type:'Note',
      trashed:deleted,is_original:false,can_delete:!deleted,can_restore:deleted,can_purge:deleted});
    if(args.op==='categories')return payload({product:'Note',policy_revision:'1',generation:String(generation),
      entries:[{id:saved,name:'Saved',active_count:counts.active,deleted_count:counts.deleted}],counts});
    if(args.op==='items')return payload({product:'Note',policy_revision:'1',generation:String(generation),
      entries:exists&&args.trashed===deleted?[entry()]:[],next_cursor:null});
    if(args.op==='find_name')return payload({generation:String(generation),entry:null});
    if(args.op==='get'||args.op==='get_boards'){
      const item={id:board,name:'Welcome Home',category_id:saved,device_type:'Note',trashed:deleted,revision:String(revision),message:frame};
      if(args.op==='get')return payload(item);
      assert.deepEqual(args.identities,[board]);
      return payload({generation:String(generation),entries:[item],remaining_ids:[]});
    }
    if(args.op==='prepare')return payload({token:{collection_id:collection,sequence:String(generation),nonce},confirmation_required:args.command==='purge'});
    if(args.op==='reconcile')return payload(receiptMissing?null:outcome);
    assert.equal(args.op,'execute');
    const delta=()=>({format:1,collection,policy_revision:'1',base_generation:String(generation-1),
      generation:String(generation),category_order:null,entries:exists?[entry()]:[]});
    if(args.command==='purge'){
      assert.deepEqual(args.arguments,{identity:board,revision:String(revision)});assert.equal(args.confirmed,true);
      assert.equal(args.delta,1);
      exists=false;outcome={generation:String(++generation),references:[],affected:null};
      return payload({...outcome,delta:delta()});
    }
    if(args.command==='create'){assert.deepEqual(args.arguments.message,frame);exists=true;}
    else{revision++;deleted=args.command==='delete';}
    outcome={generation:String(++generation),references:[[board,String(revision)]],affected:null};
    if(deleted&&loseDelete){loseDelete=false;throw Error('lost reply');}
    if(args.command==='restore'){assert.equal(args.delta,1);return payload({...outcome,delta:delta()});}
    return payload(outcome);
  }},()=>frame,null,message=>{loaded=message;});
  const find=selector=>root.querySelector(selector);
  const rows=()=>find('[data-items]').children;
  await library.refresh('saved');
  await library.save('Welcome Home',saved,frame);
  assert.equal(rows().length,1);
  assert.deepEqual(sent.filter(args=>args.op==='items').map(args=>args.limit),[32,1]);
  await rows()[0].querySelector('[data-record-list-choice]').click();
  const preview=library.previewHost;
  assert.equal(preview.children.filter(cell=>cell.className==='cell').length,45);
  assert.equal(preview.parentElement,rows()[0]);
  await rows()[0].querySelector('[data-saved-action="load"]').click();
  assert.deepEqual(loaded,frame);
  generation++; // Another client has changed the reviewed Library page.
  await rows()[0].querySelector('[data-saved-action="delete"]').click();
  assert.equal(sent.filter(args=>args.op==='prepare'&&args.command==='delete').length,0);
  assert.equal(rows().length,1);
  await rows()[0].querySelector('[data-saved-action="delete"]').click();
  assert.equal(find('[data-reconcile]').hidden,false);
  await find('[data-reconcile]').click();
  assert.equal(sent.filter(args=>args.op==='execute'&&args.command==='delete').length,1);
  assert.equal(rows().length,0);
  await library.refresh('deleted');
  assert.equal(rows()[0].querySelector('[data-deleted-action="restore"]').getAttribute('aria-label'),'restore — Welcome Home');
  const reads=()=>sent.filter(args=>['items','categories'].includes(args.op)).length;
  const beforeRestore=reads();
  await rows()[0].querySelector('[data-deleted-action="restore"]').click();
  assert.equal(reads(),beforeRestore);
  assert.deepEqual(library.categoryProjection.counts,{active:'1',deleted:'0'});
  await library.refresh('saved');
  assert.equal(rows()[0].querySelector('.record-identity-name').textContent,'Welcome Home');
  loseDelete=true;
  receiptMissing=true;
  await rows()[0].querySelector('[data-saved-action="delete"]').click();
  assert.equal(find('[data-owned-acknowledge]').hidden,false);
  await find('[data-reconcile]').click();
  assert.equal(find('[data-owned-acknowledge]').hidden,false);
  const prior=globalThis.confirm;
  globalThis.confirm=()=>true;
  try{
    generation++;
    await find('[data-owned-acknowledge]').click();
    assert.equal(library.client.unresolved,true);
    const reviews=[];
    library.confirmLibraryReview=review=>{reviews.push(review);if(reviews.length===1)generation++;return true;};
    await find('[data-owned-acknowledge]').click();
    assert.equal(library.client.unresolved,true);
    await find('[data-owned-acknowledge]').click();
    assert.equal(reviews.length,2);
    assert.deepEqual(reviews[1].items.map(item=>[item.name,item.trashed,item.message]),[['Welcome Home',true,frame]]);
    assert.ok(Object.isFrozen(reviews[1].items[0].message));
    assert.equal(library.client.unresolved,false);
    assert.equal(find('[data-owned-acknowledge]').hidden,true);
    assert.equal(sent.filter(args=>args.op==='execute'&&args.command==='delete').length,2);
    await library.refresh('deleted');
    await rows()[0].querySelector('[data-record-list-choice]').click();
    assert.equal(find('[data-purge-selected]').hidden,true);
    await find('[data-purge-selected]').click();
    assert.equal(sent.filter(args=>args.op==='prepare'&&args.command==='purge').length,0);
    const purge=rows()[0].querySelector('[data-deleted-action="purge"]');
    globalThis.confirm=()=>false;
    await purge.click();
    assert.equal(sent.filter(args=>args.op==='prepare'&&args.command==='purge').length,1);
    assert.equal(sent.filter(args=>args.op==='execute'&&args.command==='purge').length,0);
    globalThis.confirm=()=>true;
    const beforePurge=reads();
    await purge.click();
    assert.equal(reads(),beforePurge);
    assert.deepEqual(library.categoryProjection.counts,{active:'0',deleted:'0'});
    assert.equal(rows().length,0);
    assert.equal(sent.filter(args=>args.op==='execute'&&args.command==='purge').length,1);
  }finally{
    if(prior===undefined)delete globalThis.confirm;
    else globalThis.confirm=prior;
  }
}));

for(const product of ['Flagship','Note'])test(`${product} reload rejects mismatched single and batch receipts and preserves the original for lookup`,async()=>{
  const reserved={collection_id:collection,nonce,sequence:'1'};
  const policy={collection,generation:'8'};
  const client=new LibraryClient(new Set(),product),writer=client.ownedWriter;
  client.connect({user:{id:'test'},connection:{}});
  client.owned=true;
  client.ownedPolicy=async()=>policy;
  const pending={reserved,reviewScope:'boards',receiptExpectation:{generation:'7',identity:board,revision:'3'}};
  writer.persistOriginal(pending);
  writer.restoreOriginal(policy);
  let receipt={generation:'8',affected:null,references:[[saved,'4']]};
  const requests=[];
  client.transport=async(action,request)=>{requests.push(request);return receipt;};
  await assert.rejects(writer.reconcile(),{code:'invalid_library_response'});
  assert.equal(client.pending.phase,'unknown');
  assert.equal(sessionStorage.length,1);
  receipt={...receipt,references:[[board,'4']]};
  assert.equal((await writer.reconcile()).status,'committed');
  assert.equal(sessionStorage.length,0);
  assert.deepEqual(requests.map(request=>request.op),['reconcile','reconcile']);
  client.pending=null;
  writer.persistOriginal({reserved,reviewScope:'boards',receiptExpectation:{generation:'7',affected:2}});
  writer.restoreOriginal(policy);
  receipt={generation:'8',affected:1,references:[]};
  await assert.rejects(writer.reconcile(),{code:'invalid_library_response'});
  assert.equal(sessionStorage.length,1);
  receipt={...receipt,affected:2};
  assert.equal((await writer.reconcile()).status,'committed');
  assert.equal(sessionStorage.length,0);
  client.pending=null;
  writer.persistOriginal({reserved,reviewScope:'boards',receiptExpectation:{generation:'7',identity:board,revision:'3',archived:true}});
  writer.restoreOriginal(policy);
  receipt={generation:'8',affected:null,references:[[board,'4'],[board,'1']]};
  await assert.rejects(writer.reconcile(),{code:'invalid_library_response'});
  assert.equal(sessionStorage.length,1);
  receipt={...receipt,references:[[board,'4'],[saved,'2']]};
  await assert.rejects(writer.reconcile(),{code:'invalid_library_response'});
  receipt={...receipt,references:[[board,'4'],[saved,'1']]};
  assert.equal((await writer.reconcile()).status,'committed');
  assert.equal(sessionStorage.length,0);
  assert.ok(requests.every(request=>request.op==='reconcile'));
  const lookups=requests.length;
  client.pending=null;
  sessionStorage.setItem(writer.receiptKey(collection),JSON.stringify({reserved,scope:'bogus',expectation:pending.receiptExpectation}));
  writer.restoreOriginal(policy);
  await assert.rejects(writer.reconcile(),{code:'invalid_library_response'});
  assert.equal(client.pending.phase,'unknown');
  assert.equal(requests.length,lookups);
  assert.equal(sessionStorage.length,1);
});

test('Verified Note removals retain surviving rows and refuse a newer generation',()=>withRecordDom(async()=>{
  const nodes=new Map(),root=recordNode();
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const library=noteLibrary(root,new Set()),host=root.querySelector('[data-items]');
  const page={generation:'4',revision:'1',connection:library.client.generation};
  library.view='saved';library.category='';library.pageGeneration=page.generation;library.completePage=true;
  library.selected=new Set([board]);
  library.reconcileBoardRows([{id:board,revision:'1',name:'First Note'},{id:saved,revision:'2',name:'Other Note'}],null,false);
  const survivor=host.children[1];
  let current='6';
  library.client.transport=async(_action,request)=>{
    assert.equal(request.op,'categories');
    return {product:'Note',generation:current,policy_revision:'1',entries:[],counts:{active:'1'}};
  };
  const result={status:'committed',generation:'5',references:[]};
  assert.equal(await library.applyCommittedChange('delete_selected',{identities:[board]},result,page,0),false);
  assert.equal(host.children.length,2);
  current='5';
  assert.equal(await library.applyCommittedChange('delete_selected',{identities:[board]},result,page,0),true);
  assert.deepEqual(host.children,[survivor]);
  assert.equal(library.selected.size,0);
}));


test('A rejected Note carousel cursor restarts only its requested Board window',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const library=noteLibrary(root,new Set());
  const cursor=noteCursor('1','items',saved,false,1,board),requests=[];
  const meta={product:'Note',generation:'2',policy_revision:'1'};
  library.connect({connection:{connected:true},user:{id:'test'}},()=>null);
  library.client.waitForIdle=async()=>{};
  library.client.statusWhenIdle=async()=>{};
  library.client.ownedPolicy=async()=>({...meta,collection});
  library.client.transport=async(_,args)=>{
    requests.push(args);
    if(args.op==='categories')return {...meta,entries:[{id:saved,name:'Saved',active_count:'1'}],counts:{active:'1'}};
    assert.equal(args.category_id,saved);
    if(args.cursor)throw Object.assign(new Error('stale cursor'),{code:'invalid_page_cursor'});
    return {...meta,entries:[{id:board,name:'Current Note',revision:'1',category_id:saved}],next_cursor:null};
  };
  await library.refresh('boards',saved,cursor,true,false,1);
  assert.deepEqual(requests.map(request=>request.op),['items','items','categories']);
  assert.deepEqual(requests.slice(0,2).map(request=>request.cursor),[cursor,null]);
  assert.equal(library.pageCursor,null);
  assert.equal(library.previousCursor,null);
  assert.equal(library.completePage,true);
  assert.equal(library.readFailed,false);
  assert.deepEqual(library.visibleEntries().map(row=>row.id),[board]);
}));

test('Closing Note for Flagship retires held Saved and Deleted pages before they can paint',()=>withRecordDom(async()=>{
  for(const view of ['saved','deleted']){
    const root=recordNode(),nodes=new Map();
    root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
    const library=noteLibrary(root,new Set());
    library.connect({connection:{connected:true},user:{id:'test'}},()=>null);
    const started=Promise.withResolvers(),held=Promise.withResolvers();
    library.client.waitForIdle=async()=>{};
    library.client.statusWhenIdle=async()=>{};
    library.client.ownedPolicy=async()=>({collection,generation:'1',policy_revision:'1'});
    library.client.transport=async(_,args)=>{
      if(args.op==='categories')return {product:'Note',policy_revision:'1',generation:'1',entries:[],counts:{active:'1',deleted:'1'}};
      assert.equal(args.trashed,view==='deleted');
      started.resolve();
      return held.promise;
    };
    const read=library.refresh(view);
    await started.promise;
    library.close();
    held.resolve({product:'Note',policy_revision:'1',generation:'1',entries:[{id:board,name:'Retired',revision:'1'}]});
    await read;
    assert.equal(root.querySelector('[data-items]').children.length,0);
    assert.equal(library.pageGeneration,null);
  }
}));

test('Note inline rename and category drop use revision-bound shared commands',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const destination='55555555-5555-4555-8555-555555555555';
  const row={id:board,name:'Original Note',revision:'1',category_id:saved,captured_utc:'2026-08-20T00:00:00Z'};
  let generation=1,receipt,original;
  const sent=[];
  const library=noteLibrary(root,new Set());
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(request){
    if(request.action==='status')return {state:'ready',error:null,connected:true};
    const args=JSON.parse(request.payload);sent.push(args);
    const model={product:'Note',generation:String(generation),policy_revision:'1'};
    if(args.op==='policy')return packet({collection,generation:model.generation,policy_revision:'1',group:null,role:null,aliases:{}});
    assert.equal(args.version,2);assert.equal(args.product,'Note');
    if(args.op==='get_boards')return packet(moveMetadata(args,[row]));
    if(args.op==='categories')return packet({...model,counts:{active:'1',deleted:'0'},entries:[
      {id:saved,name:'Saved',active_count:row.category_id===saved?'1':'0'},
      {id:destination,name:'Destination',active_count:row.category_id===destination?'1':'0'},
    ]});
    if(args.op==='items')return packet({...model,entries:!args.category_id||args.category_id===row.category_id?[{...row}]:[],next_cursor:null});
    if(args.op==='reconcile_direct'){
      assert.equal(args.nonce,original.nonce);
      assert.equal(args.generation,original.generation);
      return packet(receipt);
    }
    assert.equal(args.op,'direct');
    assert.ok(args.nonce);
    assert.equal(args.policy_revision,'1');
    assert.equal(args.generation,model.generation);
    assert.equal(args.arguments.identity,row.id);assert.equal(args.arguments.revision,row.revision);
    original=args;
    row.revision=String(++generation);
    assert.ok(['rename','move','edit'].includes(args.command));
    if(args.arguments.name)row.name=args.arguments.name;
    if(args.arguments.category_id)row.category_id=args.arguments.category_id;
    receipt={generation:String(generation),references:[[board,row.revision]],affected:null};
    if(args.command==='move')throw Error('lost response');
    assert.equal(args.delta,1);
    return packet({...receipt,delta:{format:1,collection,policy_revision:'1',base_generation:args.generation,
      generation:receipt.generation,category_order:null,entries:[{...row,device_type:'Note',is_original:false,
        trashed:false,frame_unchanged:true}]}});
  }},()=>null);
  const find=selector=>root.querySelector(selector);
  const item=()=>find('[data-items]').children[0];
  await library.refresh('saved',saved);
  const rename=()=>item().querySelector('[data-saved-action="edit"]');
  const name=()=>item().querySelector('.record-identity-name').textContent;
  rename().click();
  const editor=()=>item().querySelector('[data-saved-editor]');
  editor().querySelector('[data-library-name]').value='Cancelled name';
  editor().querySelector('[data-inline-cancel]').click();
  assert.equal(name(),'Original Note');
  assert.equal(rename().focused,true);
  rename().focused=false;
  rename().click();
  let escapeHandled=false;
  editor().querySelector('[data-library-name]').value='Escaped name';
  editor().onkeydown({key:'Escape',preventDefault(){escapeHandled=true;},stopPropagation(){}});
  assert.equal(escapeHandled,true);
  assert.equal(name(),'Original Note');
  assert.equal(rename().focused,true);
  assert.equal(sent.filter(args=>['direct','prepare','execute'].includes(args.op)).length,0);
  rename().click();
  const form=editor();
  const formInput=form.querySelector('[data-library-name]');
  assert.equal(library.keyboard.api.names,library.savedDrag.owner.names);
  assert.notEqual(library.keyboard.api.names.key('Ａ'),library.keyboard.api.names.key('A'));
  formInput.value='\u0085';formInput.oninput();
  assert.equal(form.querySelector('[data-inline-save]').disabled,true);
  formInput.value='\u0085\ufeffRenamed Note\u0085';formInput.oninput();
  const beforeRename=sent.length;
  await form.querySelector('[data-inline-save]').click();
  assert.equal(name(),'\ufeffRenamed Note');
  assert.equal(sent.slice(beforeRename).some(args=>['items','categories','library_peer_delta'].includes(args.op)),false);
  assert.equal(rename().focused,true,'Verified refresh returns focus to the renamed row action.');
  const externalFocus=recordNode();
  root.getRootNode=()=>({activeElement:null});
  root.ownerDocument={activeElement:externalFocus};
  const previousAction=rename();
  previousAction.focused=false;
  rename().click();
  const secondForm=editor();
  const secondFormInput=secondForm.querySelector('[data-library-name]');
  secondFormInput.value='Final Note';secondFormInput.oninput();
  await secondForm.querySelector('[data-inline-save]').click();
  assert.equal(name(),'Final Note');
  assert.equal(rename(),previousAction,'Rename keeps the existing action node.');
  assert.equal(rename().focused,false,'Verified refresh must leave external focus in place.');
  const gesture=dragBoard(library,item());
  const categoryButtons=()=>[...library.categoryRail.querySelectorAll('[data-category-id]')];
  const source=categoryButtons().find(button=>button.dataset.categoryId===saved);
  const target=categoryButtons().find(button=>button.dataset.categoryId===destination);
  assert.equal(gesture.accepts(source),false);
  assert.equal(gesture.accepts(target),true);
  await gesture.drop(target);
  assert.equal(find('[data-reconcile]').hidden,false);
  await find('[data-reconcile]').click();
  assert.equal(find('[data-items]').children.length,0);
  await library.refresh('saved',destination);
  assert.equal(name(),'Final Note');
  assert.deepEqual(categoryButtons().map(button=>button.children.map(label=>label.textContent)),
    [['All categories','1'],['Destination','1'],['Saved','0']]);
  rename().click();
  const combined=editor(),combinedName=combined.querySelector('[data-library-name]');
  combinedName.value='Moved and renamed';
  combined.querySelector('[data-category]').value=saved;
  combinedName.oninput();
  const beforeEdit=sent.length;
  await combined.querySelector('[data-inline-save]').click();
  assert.equal(find('[data-items]').children.length,0);
  assert.equal(sent.slice(beforeEdit).some(args=>['items','categories','library_peer_delta'].includes(args.op)),false);
  assert.deepEqual(categoryButtons().map(button=>button.children.map(label=>label.textContent)),
    [['All categories','1'],['Destination','0'],['Saved','1']]);
  await library.refresh('saved',saved);
  assert.equal(name(),'Moved and renamed');
  assert.deepEqual(sent.filter(args=>args.op==='direct').map(args=>args.command),['rename','rename','move','edit']);
  assert.equal(sent.filter(args=>args.op==='reconcile_direct').length,1);
}));

test('Note Saved appends through continuous paging and retires a confirmed Save when the form closes',()=>withRecordDom(async()=>{
  const root=recordNode('dialog'),nodes=new Map();
  root.querySelector=selector=>{
    if(!nodes.has(selector)){const node=recordNode();nodes.set(selector,node);root.append(node);}
    return nodes.get(selector);
  };
  const library=noteLibrary(root,new Set(['Blank']));
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const first={id:board,name:'First',revision:'1',category_id:saved};
  const second={id:nonce,name:'Second',revision:'1',category_id:saved};
  const meta={product:'Note',generation:'1',policy_revision:'1'};
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  const commands=[];
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
    if(wire.action==='status')return {state:'ready',error:null,connected:true};
    const args=JSON.parse(wire.payload);commands.push(args.op);
    if(args.op==='policy')return packet({...meta,collection,group:null,role:null,aliases:{}});
    if(args.op==='categories')return packet({...meta,entries:[],counts:{active:'2',deleted:'0'}});
    if(args.op==='items')return packet({...meta,entries:args.cursor?[second]:[first],
      next_cursor:args.cursor?null:noteCursor(meta.generation,'items-recent',args.category_id,args.trashed,1,first.id)});
    if(args.op==='find_name')return packet({generation:'1',entry:{...first,device_type:'Note',trashed:false,is_original:false,message:frame}});
    if(args.op==='get')return packet({...first,device_type:'Note',trashed:false,message:frame});
    if(args.op==='prepare')return packet({token:{collection_id:collection,sequence:'1',nonce},confirmation_required:true});
    assert.fail('A retired Save must not execute a mutation');
  }},()=>frame);
  await library.refresh('saved');
  await library.focusRecord(first.id);
  const firstRow=library.rowBindings.get(first.id).row,preview=library.previewHost;
  await library.continuousBoards.load();
  assert.deepEqual(library.visibleEntries().map(row=>row.id),[first.id,second.id]);
  assert.equal(library.rowBindings.get(first.id).row,firstRow);
  assert.equal(library.previewHost,preview);
  await library.refresh('saved','',null,true,true);
  assert.deepEqual(library.visibleEntries().map(row=>row.id),[first.id,second.id]);
  assert.equal(library.rowBindings.get(first.id).row,firstRow);

  let open=true;
  library.confirmOverwrite=async()=>{open=false;return true;};
  await library.save(first.name,saved,frame,()=>open);
  assert.ok(commands.includes('find_name'));
  assert.ok(commands.includes('prepare'));
  assert.ok(!commands.includes('execute'));
  assert.equal(library.client.unresolved,false);
}));


test('Switching products retires a held observation without blocking the new Board window', async()=>{
  for(const [outgoing,incoming] of [['Flagship','Note'],['Note','Flagship']]){
    const presentation=new LibraryBoardPresentation();
    const authority={collection:'library',policy_revision:'1'};
    const earlier=presentation.startPage(active=>active);
    let release;
    const oldClient={boardObservationPage:()=>new Promise(resolve=>{release=resolve;})};
    const oldRead=assert.rejects(
      presentation.readBoardObservation(oldClient,null,authority,{},'1',earlier.check),
      {code:'owned_cancelled'});
    const latest=presentation.startPage(active=>active);
    const newPage={generation:'2',entries:[{id:incoming}]};
    const newClient={boardObservationPage:async()=>newPage};
    const page=await presentation.readBoardObservation(newClient,null,authority,{},'2',latest.check);
    assert.equal(page,newPage);
    release({generation:'1',entries:[{id:outgoing}]});
    await oldRead;
    presentation.finishPage(earlier);
    assert.equal(latest.current(),true);
    await assert.rejects(presentation.readBoardObservation(newClient,null,authority,{},'3',latest.check),
      {code:'stale_page'});
    presentation.finishPage(latest);
  }
});
