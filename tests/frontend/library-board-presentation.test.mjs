import {createBoardOverwriteReview,LibraryClient,readLibraryBoardEnvelope} from '../../custom_components/vestahome/frontend/library-client.js';
import {createOwnedLibraryConsent} from '../../custom_components/vestahome/frontend/owned-library-ui.js';
import {installLibrarySurfaceActions} from '../../custom_components/vestahome/frontend/library-surface-actions.js';
import assert from 'node:assert/strict';
import test from 'node:test';
import './library-session.mjs';
import {thumbnailFixture} from './thumbnail-render-fixture.mjs';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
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
for(const product of ['Flagship','Note'])test(`${product} Board reads cannot paint after an expander round trip`,async()=>{
  const owner={workspace:{},library:{open:true},view:'saved',librarySession:1,
    client:{product},recordRotations:{section:'boards',navigationRevision:0}};
  const presentation=new LibraryBoardPresentation();
  const viewing=captureBoardView(owner),reply=Promise.withResolvers();
  const earlier=presentation.loadWindow(active=>()=>active()&&viewing(),()=>({
    prepare:()=>reply.promise,adopt:()=>assert.fail('The retired Board scope must not adopt.'),
    paint:()=>assert.fail('The retired Board scope must not render.'),
  }));
  owner.recordRotations.section='rotations';owner.recordRotations.navigationRevision++;
  owner.recordRotations.section='boards';owner.recordRotations.navigationRevision++;
  reply.resolve({});
  await assert.rejects(earlier,{code:'owned_cancelled'});
  assert.equal(captureBoardView(owner)(),true);
});

test('Shared overwrite review displays the exact prepared frame for the captured revision',async()=>{
  const before={version:1,rows:3,columns:15,bits:[]},after=Object.freeze({...before,bits:Object.freeze(['prepared'])});
  const shown=[];
  const review=createBoardOverwriteReview({id:board,revision:'2',name:'Reviewed Note',message:before},
    ()=>{},(...args)=>{shown.push(args);return true;});
  assert.equal(await review({arguments:{identity:board,revision:'1',message:after}}),false);
  assert.equal(await review({arguments:{identity:board,revision:'2',message:after}}),true);
  assert.deepEqual(shown,[['Reviewed Note',before,after]]);
});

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

function boardPanel(document,product,view='saved'){
  const fixture=thumbnailFixture(document,{category:saved}),panel=fixture.value;
  const noop=()=>{};
  Object.assign(panel,{view,client:new LibraryClient(new Set(['Blank','White']),product==='Note'?'Note':null),
    pageScope:null,categoryPage:null,pageEntries:[],undo:[],rotation:{invalidate:noop},galleryReady:false,
    items:LibraryPanel.prototype.items,clearInlineLibraryPreview:LibraryPanel.prototype.clearInlineLibraryPreview,
    closeLibraryContext:noop,clearDrag:noop,markNameError:noop,reportInlineDuplicate:()=>false,
    libraryLayout:{retire:noop,view:noop,syncInsets:noop},
    purge:recordNode('dialog'),ownedUi:{cancel:noop},save:recordNode('dialog')});
  for(const [tag,key] of [['h2'],['p'],['button','submit'],['button','close'],['ul','recoveryItems'],['p','error'],['p','status']]){
    const node=recordNode(tag);
    if(key)node.dataset[key]='';
    panel.purge.append(node);
  }
  panel.purge.onclose=()=>queueMicrotask(()=>panel.getLibraryRecovery().retireReview());
  installLibrarySurfaceActions(panel.library,action=>panel.runSurfaceAction(action));
  return {...fixture,panel,client:panel.client};
}

function boardWire(product,collection,saved){
  const note=product==='Note',packet=result=>({payload:JSON.stringify({version:2,result})});
  const evidence=model=>note?model:{generation:model.generation};
  const category=(model,active,deleted)=>({...evidence(model),counts:{active,deleted,saved_active:active,saved_deleted:deleted},
    entries:[{id:saved,name:'Saved',category_id:null,revision:'1',active_count:active,deleted_count:deleted}],next_cursor:null});
  function items(request,model,visible,rail){
    assert.equal(request.product,note?'Note':undefined);
    const start=Number(request.cursor?.position??0),rows=visible.slice(start,start+request.limit);
    const scope=(note?!request.include_originals:request.users_only)?'catalog-user-items':'catalog-items';
    return {...evidence(model),entries:rows.map(row=>{
      const {can_delete,can_restore,can_purge,is_original,private:isPrivate=false,...base}=row;
      return {...base,category_name:'Saved',captured_utc:'2026-01-01T00:00:00Z',
        ...(!note||request.include_originals||request.include_permissions?{is_original}:{}),
        ...(request.include_permissions?{can_delete,can_restore,can_purge,...(note?{private:isPrivate}:{})}:{}),
        ...(!note?{ownership:{owner_group:collection,creator_computer:'synthetic',private:isPrivate,lineage:row.id}}:{})};
    }),
      ...(request.include_categories?{category_page:rail}:{}),
      next_cursor:start+rows.length<visible.length?{collection_id:collection,generation:model.generation,
        scope:[scope+(request.recent?'-recent':''),request.category_id??null,request.trashed,product??'Flagship'],
        position:String(start+rows.length),identity:rows.at(-1).id}:null};
  }
  return {packet,category,items};
}

for(const product of ['Flagship','Note'])for(const view of ['saved','deleted']){
  test(`${product} ${view} labels private rows on the first and continued pages, leaving public rows unmarked`,()=>withRecordDom(async document=>{
    const {panel,client}=boardPanel(document,product,view),deleted=view==='deleted';
    const {packet,category,items}=boardWire(product,collection,saved);
    const model={product,generation:'1',policy_revision:'1'},rail=category(model,deleted?'0':'33',deleted?'33':'0');
    const rows=Array.from({length:33},(_,i)=>({
      id:`11111111-4444-4444-8444-${String(i).padStart(12,'0')}`,revision:'1',category_id:saved,
      name:'Row '+i,is_original:false,private:i%2===0,can_delete:!deleted,can_restore:deleted,can_purge:deleted,
      ...(deleted?{deleted_utc:'2026-12-01T00:00:00Z'}:{}),
    }));
    client.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
      if(wire.action==='status')return {state:'ready',error:null,connected:true,catalog:true};
      const request=JSON.parse(wire.payload);
      if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
      if(request.op==='categories')return packet(rail);
      assert.equal(request.op,'items');
      return packet(items(request,model,rows,rail));
    }});
    await client.status();
    await panel.items(null,()=>{});
    assert.equal(panel.boardListRows.size,32);
    await panel.getContinuousBoards().load();
    assert.equal(panel.boardListRows.size,33);
    for(const row of rows){
      const binding=panel.boardListRows.get(row.id);
      assert.equal(Boolean(binding.row.querySelector('[data-board-status="private"]')),row.private,row.name);
    }
  }));
}

function boardExample(product,id=board){
  const row={id,name:'Board '+id.slice(0,3),revision:'1',category_id:saved,is_original:false,
    can_delete:true,can_restore:false,can_purge:false};
  const [rows,columns]=product==='Note'?[3,15]:[6,22];
  const message={version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('White'))};
  const item={...row,message,device_type:product,trashed:false,deleted_utc:null,captured_utc:'2026-01-01T00:00:00Z',
    ownership:{owner_group:null,creator_computer:null,private:false,lineage:id}};
  return {row,item};
}

for(const product of ['Flagship','Note'])for(const scenario of ['current','stale','retired','denied']){
  test(`${product} gallery paints only verified frames into the original slots (${scenario})`,()=>withRecordDom(async document=>{
    const {panel,client}=boardPanel(document,product,'boards');
    const {packet,category,items}=boardWire(product,collection,saved);
    const model={product,generation:'1',policy_revision:'1'},rail=category(model,'3','0');
    const examples=[board,nonce,collection].map(id=>boardExample(product,id));
    const rows=examples.map(x=>x.row),frames=examples.map(x=>x.item);
    const held=Promise.withResolvers(),batches=[],points=[];
    client.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
      if(wire.action==='status')return {state:'ready',error:null,connected:true,catalog:true};
      const request=JSON.parse(wire.payload);
      if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
      if(request.op==='items')return packet(items(request,model,rows,rail));
      if(request.op==='categories')return packet(rail);
      if(request.op==='get'){
        points.push(request.identity);
        return packet(frames.find(frame=>frame.id===request.identity));
      }
      assert.equal(request.op,'get_boards');
      batches.push(request);
      await held.promise;
      if(scenario==='denied')throw Object.assign(new Error('Denied'),{code:'unauthorized'});
      return packet({generation:scenario==='stale'?'2':'1',entries:frames});
    }});
    await client.status();
    await panel.items(null,()=>{},0,{reason:'initial'});
    const tiles=rows.map(row=>panel.thumbnailVisuals.get(row.id).button);
    assert.equal(panel.thumbnailPayloads.size,0);
    const read=panel.boardFrameRead.task;
    await new Promise(resolve=>setImmediate(resolve));
    if(scenario==='retired')panel.view='saved';
    held.resolve();
    await read;
    assert.equal(batches.length,1);
    assert.equal(batches[0].presentation,true);
    assert.equal(batches[0].product,product==='Note'?'Note':undefined);
    assert.deepEqual(batches[0].identities,rows.map(row=>row.id));
    assert.deepEqual(points,scenario==='stale'?rows.map(row=>row.id):[]);
    if(scenario==='current'||scenario==='stale'){
      assert.equal(panel.selected.id,rows[0].id);
      assert.deepEqual(rows.map(row=>panel.thumbnailPayloads.get(row.id).message),frames.map(frame=>frame.message));
      rows.forEach((row,index)=>assert.equal(panel.thumbnailVisuals.get(row.id).button,tiles[index]));
    }else{
      assert.equal(panel.selected,null);
      assert.equal(panel.thumbnailPayloads?.size??0,0);
      if(scenario==='denied')assert.equal(panel.pageScope,null);
    }
  }));
}

for(const product of ['Flagship','Note'])for(const scenario of ['load','stale revision','retired','changed authority']){
  test(`${product} Saved adopts the scoped rail, previews a row and rechecks it before draft load (${scenario})`,()=>withRecordDom(async document=>{
    const {panel,client}=boardPanel(document,product);
    const {packet,category,items}=boardWire(product,collection,saved);
    const model={product,generation:'1',policy_revision:'1'},rail=category(model,'1','0');
    const {row,item}=boardExample(product),{message}=item;
    const loads=[],points=[],pages=[];
    Object.assign(panel.workspace,{edit:apply=>apply(),draft:{load:(frame,_,id)=>loads.push({frame,id})}});
    client.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
      if(wire.action==='status')return {state:'ready',error:null,connected:true,catalog:true};
      const request=JSON.parse(wire.payload);
      if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
      if(request.op==='items'){
        pages.push(request);
        return packet(items(request,model,[row],rail));
      }
      if(request.op==='categories')return packet(rail);
      assert.equal(request.op,'get');
      points.push(request);
      if(points.length===2){
        if(scenario==='stale revision')return packet({...item,revision:'2'});
        if(scenario==='retired')panel.epoch++;
        if(scenario==='changed authority')model.policy_revision='2';
      }
      return packet(item);
    }});
    await client.status();
    await panel.items(null,()=>{});
    assert.equal(pages[0].include_categories,true);
    assert.equal(panel.categoryPage.counts.active,'1');
    assert.equal(panel.categoryPage.entries[0].id,saved);
    assert.equal(panel.pageScope.authority.collection,collection);
    await panel.selectRecordItem(panel.pageEntries[0]);
    assert.deepEqual(panel.selected?.message,message);
    await panel.loadSelected();
    assert.deepEqual(points.map(point=>point.identity),[board,board]);
    assert.deepEqual(loads,scenario==='load'?[{frame:message,id:board}]:[]);
    assert.equal(panel.library.open,scenario!=='load');
  }));
}

for(const product of ['Flagship','Note'])for(const scenario of ['complete','lost reply','partially loaded','restore','restore lost reply','restore invalid delta','restore policy loss','purge','purge lost reply','delete rotation fallback','short','short denied','cancel delete','purge cancel','purge stale','delete 64','delete 65','delete 137','delete 137 lost reply']){
  const count=scenario.startsWith('short')?2:Number(scenario.split(' ')[1])||73;
  test(`${product} settles a ${count}-record selection in bounded writes (${scenario})`,()=>withRecordDom(async document=>{
    const restoring=scenario.startsWith('restore'),purging=scenario.startsWith('purge'),fromDeleted=restoring||purging,
      loseReply=scenario.includes('lost reply'),
      partial=scenario==='partially loaded',policyLoss=scenario==='restore policy loss';
    const command=purging?'purge_selected':restoring?'restore_selected':'delete_selected';
    const invalidDelta=scenario==='restore invalid delta',prunesRotation=scenario==='delete rotation fallback';
    const {panel,client}=boardPanel(document,product,fromDeleted?'deleted':'saved');
    const {packet,category,items}=boardWire(product,collection,saved),root=panel.library,dialog=panel.purge;
    const selection=panel.view+'Selection';
    const retained=['complete','restore','purge','short','short denied'].includes(scenario)?2:0;
    const rows=Array.from({length:partial?105:count+retained},(_,index)=>({
      id:`11111111-4444-4444-8444-${String(index).padStart(12,'0')}`,
      name:`Board ${index}`,
      revision:'1',category_id:saved,is_original:false,can_delete:!fromDeleted,can_restore:fromDeleted,can_purge:purging,
      ...(fromDeleted?{deleted_utc:'2026-12-01T00:00:00Z'}:{}),
    }));
    let generation=1,receipt,visible=[...rows],prepares=0;
    if(scenario==='short denied')rows[1].can_delete=false;
    const sent=[], reads=[];let lookups=0,categoryReads=0;
    let shown=0;
    panel.show=element=>{assert.equal(element,dialog);dialog.open=true;shown++;};
    client.confirmOwnedChange=createOwnedLibraryConsent(client,{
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
      await panel.getLibraryRecovery().submitBulkSelection(command);
      assert.equal(shown,1);
    }
    client.connect({connection:{connected:true},user:{id:'test'},async callWS(wire){
      if(wire.action==='status')return {state:'ready',error:null,connected:true,catalog:true};
      const request=JSON.parse(wire.payload),model={product,generation:String(generation),
        policy_revision:policyLoss&&sent.length?'2':'1'};
      if(request.op==='policy')return packet({...model,collection,group:null,role:null,aliases:{}});
      const active=String(purging?0:restoring?rows.length-visible.length:visible.length),
        deleted=String(fromDeleted?visible.length:rows.length-visible.length);
      const rail=category(model,active,deleted);
      if(request.op==='categories'){categoryReads++;return packet(rail);}
      if(request.op==='items'){reads.push(request);return packet(items(request,model,visible,rail));}
      if(request.op==='prepare'){
        prepares++;
        assert.deepEqual(request.arguments.revisions,request.arguments.identities.map(id=>visible.find(row=>row.id===id).revision));
        return packet({token:{collection_id:collection,sequence:String(generation),nonce},confirmation_required:purging||scenario.startsWith('delete ')});
      }
      if(request.op==='reconcile'){lookups++;return packet(receipt);}
      assert.equal(request.op,'execute');
      assert.equal(request.command,command);
      const identities=request.arguments.identities;
      assert.deepEqual(request.arguments.revisions,identities.map(id=>visible.find(row=>row.id===id).revision));

      assert.equal(panel.boardListRows.size,visible.length-(partial?9:0));
      assert.equal(panel.categoryPage.counts[fromDeleted?'deleted':'active'],String(visible.length));
      sent.push(identities);
      const base=String(generation),before=new Map(visible.map(row=>[row.id,row]));
      visible=visible.filter(row=>!identities.includes(row.id));
      receipt={generation:String(++generation),references:[],affected:identities.length};
      if(loseReply&&sent.length===2)throw Error('lost response');
      assert.equal(request.delta,1);
      const entries=purging?[]:identities.map((id,position)=>restoring
        ?{id,position,category_id:saved,name:before.get(id).name,device_type:product,is_original:false,trashed:false,
          revision:invalidDelta?'40':'2'}
        :{id,position,revision:'2',deleted_utc:'2026-12-01T00:00:00Z'});
      return packet({...receipt,delta:{format:1,collection,policy_revision:'1',base_generation:base,
        generation:receipt.generation,category_order:null,entries,
        ...(purging?{removed:identities.map(id=>[id,before.get(id).revision])}:{}),
        ...(prunesRotation?{rotations:[{revision:'2'}]}:{})}});
    }});
    await client.status();
    await panel.items(null,()=>{});
    assert.equal(panel.boardListRows.size,Math.min(rows.length,32));
    if(partial){
      await panel.getContinuousBoards().load();
      await panel.getContinuousBoards().load();
      assert.equal(panel.boardListRows.size,96);
    }else await panel.selectAllRecordBoards();
    const unaffected=retained?panel.boardListRows.get(rows.at(-1).id).button:null;
    if(retained||partial)panel[selection]=new Set(rows.slice(0,count).map(row=>row.id));
    assert.equal(panel[selection].size,count);
    const before=categoryReads,beforeRows=reads.length;
    await selectAction();
    if(scenario.includes('cancel')||scenario==='purge stale'){
      assert.equal(prepares,0);assert.equal(sent.length,0);assert.equal(client.unresolved,false);
      return;
    }

    if(retained){
      assert.equal(reads.length,beforeRows);
      assert.equal(categoryReads,before);
    }
    if(scenario==='short denied'){
      assert.equal(prepares,0);
      assert.equal(sent.length,0);
      assert.equal(panel.boardListRows?.size??0,rows.length);
      assert.equal(client.unresolved,false);
      return;
    }
    if(policyLoss){
      assert.deepEqual(sent.map(batch=>batch.length),[64]);
      assert.equal(panel.pageScope,null);
      assert.equal(panel.boardListRows?.size??0,0);
      assert.equal(client.unresolved,false);
      return;
    }
    const submitted=loseReply?Math.min(128,count):count;
    assert.deepEqual(sent.map(batch=>batch.length),Array.from({length:Math.ceil(submitted/64)},(_,i)=>Math.min(64,submitted-i*64)));
    assert.deepEqual(sent.flat(),rows.slice(0,submitted).map(row=>row.id));
    const permissionReads=reads.filter(read=>read.include_permissions);
    const preflights=permissionReads.filter(read=>read.limit===64);
    // A scoped page that already carries permissions needs no repeat lookup.
    if(partial||invalidDelta){
      assert.ok(preflights.length<=(partial?5:3));
      assert.equal(reads.filter(read=>read.limit===32).length,partial?5:3);
    }else assert.equal(preflights.length,Math.ceil(count/64)+(prunesRotation?1:0));
    assert.equal(client.unresolved,loseReply);
    if(loseReply){
      assert.equal(panel.boardListRows?.size??0,count-64);
      await panel.runSurfaceAction('reconcile');
    }
    assert.equal(panel.boardListRows?.size??0,partial?32:retained+count-submitted);
    if(unaffected)assert.equal(panel.boardListRows.get(rows.at(-1).id).button,unaffected);
    assert.equal(sent.length,Math.ceil(submitted/64));
    assert.equal(lookups,loseReply?1:0);
    assert.equal(client.unresolved,false);
  }));
}
