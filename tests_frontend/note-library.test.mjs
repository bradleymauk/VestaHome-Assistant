import assert from 'node:assert/strict';
import test from 'node:test';
import {NoteLibrary} from '../custom_components/vestahome/frontend/note-library.js';
import {OwnedLibraryWriter} from '../custom_components/vestahome/frontend/owned-library-writer.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

const collection='11111111-1111-4111-8111-111111111111';
const saved='22222222-2222-4222-8222-222222222222';
const board='33333333-3333-4333-8333-333333333333';
const nonce='44444444-4444-4444-8444-444444444444';

test('Note Library handles stale rows, lost replies and an explicit review of a missing receipt',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Heart'))};
  let generation=1,revision=1,deleted=false,exists=false,outcome,loseDelete=true,receiptMissing=false;
  const sent=[];
  const library=new NoteLibrary(root,new Set(['Heart']),{},saved);
  const payload=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(request){
    if(request.action==='status')return {state:'ready',error:null,connected:true};
    const args=JSON.parse(request.payload);sent.push(args);
    if(args.op==='policy')return payload({collection,generation:String(generation),policy_revision:'1',group:null,role:null,aliases:{}});
    assert.equal(args.version,3);assert.equal(args.product,'Note');
    if(args.op==='categories')return payload({product:'Note',policy_revision:'1',generation:String(generation),entries:[],counts:{active:String(+exists&&!deleted?1:0),deleted:String(+exists&&deleted?1:0)}});
    if(args.op==='items')return payload({product:'Note',policy_revision:'1',generation:String(generation),entries:exists&&args.trashed===deleted?[{id:board,name:'Welcome Home',revision:String(revision)}]:[],next_cursor:null});
    if(args.op==='get')return payload({id:board,device_type:'Note',revision:String(revision),message:frame});
    if(args.op==='prepare')return payload({token:{collection_id:collection,sequence:String(generation),nonce},confirmation_required:args.command==='purge_selected'});
    if(args.op==='reconcile')return payload(receiptMissing?null:outcome);
    assert.equal(args.op,'execute');
    if(args.command==='purge_selected'){
      assert.deepEqual(args.arguments.identities,[board]);assert.equal(args.confirmed,true);
      exists=false;outcome={generation:String(++generation),references:[],affected:1};
      return payload(outcome);
    }
    if(args.command==='create'){assert.deepEqual(args.arguments.message,frame);exists=true;}
    else{revision++;deleted=args.command==='delete';}
    outcome={generation:String(++generation),references:[[board,String(revision)]],affected:null};
    if(deleted&&loseDelete){loseDelete=false;throw Error('lost reply');}
    return payload(outcome);
  }},()=>frame);
  const find=selector=>root.querySelector(selector);
  const rows=()=>find('[data-note-rows]').children;
  await library.refresh('saved');
  find('[data-note-name]').value='Welcome Home';
  await find('[data-note-save]').click();
  assert.equal(rows().length,1);
  assert.deepEqual(sent.filter(args=>args.op==='items').map(args=>args.limit),[32,1]);
  await rows()[0].children[0].click();
  assert.equal(find('[data-note-preview]').children.length,45);
  generation++; // Another client has changed the reviewed Library page.
  await rows()[0].children[1].click();
  assert.equal(sent.filter(args=>args.op==='prepare'&&args.command==='delete').length,0);
  assert.equal(rows().length,1);
  await rows()[0].children[1].click();
  assert.equal(find('[data-note-outcome]').hidden,false);
  await find('[data-note-outcome]').click();
  assert.equal(sent.filter(args=>args.op==='execute'&&args.command==='delete').length,1);
  assert.equal(rows().length,0);
  await library.refresh('deleted');
  assert.equal(rows()[0].children[1].textContent,'Restore');
  await rows()[0].children[1].click();
  await library.refresh('saved');
  assert.equal(rows()[0].children[0].textContent,'Welcome Home');
  loseDelete=true;
  receiptMissing=true;
  await rows()[0].children[1].click();
  await find('[data-note-outcome]').click();
  assert.equal(find('[data-note-review]').hidden,false);
  const prior=globalThis.confirm;
  globalThis.confirm=()=>true;
  try{
    generation++;
    await find('[data-note-review]').click();
    assert.equal(library.client.unresolved,true);
    await find('[data-note-review]').click();
    assert.equal(library.client.unresolved,false);
    assert.equal(find('[data-note-review]').hidden,true);
    assert.equal(sent.filter(args=>args.op==='execute'&&args.command==='delete').length,2);
    await library.refresh('deleted');
    const selected=rows()[0].children[2];
    selected.checked=true;selected.onchange();
    assert.equal(find('[data-note-purge]').disabled,false);
    globalThis.confirm=()=>false;
    await find('[data-note-purge]').click();
    assert.equal(sent.filter(args=>args.op==='execute'&&args.command==='purge_selected').length,0);
    globalThis.confirm=()=>true;
    const pageReads=sent.filter(args=>args.op==='items').length;
    await find('[data-note-purge]').click();
    assert.equal(sent.filter(args=>args.op==='items').length,pageReads);
    assert.equal(rows().length,0);
    assert.equal(sent.filter(args=>args.op==='execute'&&args.command==='purge_selected').length,1);
  }finally{
    if(prior===undefined)delete globalThis.confirm;
    else globalThis.confirm=prior;
  }
}));

test('Note reload rejects mismatched single and batch receipts and preserves the original for lookup',async()=>{
  const storage=new Map();
  const prior=globalThis.sessionStorage;
  globalThis.sessionStorage={
    getItem:key=>storage.get(key),
    setItem:(key,value)=>storage.set(key,value),
    removeItem:key=>storage.delete(key),
  };
  try{
    const reserved={collection_id:collection,nonce,sequence:'1'};
    const policy={collection,generation:'8'};
    const client={product:'Note',owned:true,generation:1,hass:{user:{id:'test'}},ownedPolicy:async()=>policy};
    const writer=new OwnedLibraryWriter(client,code=>Object.assign(new Error(code),{code}));
    const pending={reserved,noteExpectation:{generation:'7',identity:board,revision:'3'}};
    writer.persistOriginal(pending);
    writer.restoreOriginal(policy);
    let receipt={generation:'8',affected:null,references:[[saved,'4']]};
    const requests=[];
    client.transport=async(action,request)=>{requests.push(request);return receipt;};
    await assert.rejects(writer.reconcile(),{code:'invalid_library_response'});
    assert.equal(client.pending.phase,'unknown');
    assert.equal(storage.size,1);
    receipt={...receipt,references:[[board,'4']]};
    assert.equal((await writer.reconcile()).status,'committed');
    assert.equal(storage.size,0);
    assert.deepEqual(requests.map(request=>request.op),['reconcile','reconcile']);
    client.pending=null;
    writer.persistOriginal({reserved,noteExpectation:{generation:'7',affected:2}});
    writer.restoreOriginal(policy);
    receipt={generation:'8',affected:1,references:[]};
    await assert.rejects(writer.reconcile(),{code:'invalid_library_response'});
    assert.equal(storage.size,1);
    receipt={...receipt,affected:2};
    assert.equal((await writer.reconcile()).status,'committed');
    assert.equal(storage.size,0);
    assert.ok(requests.every(request=>request.op==='reconcile'));
  }finally{
    if(prior===undefined)delete globalThis.sessionStorage;
    else globalThis.sessionStorage=prior;
  }
});

test('Verified Note removals retain surviving rows and refuse a newer generation',()=>withRecordDom(async()=>{
  const nodes=new Map(),root=recordNode();
  root.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,recordNode());
    return nodes.get(selector);
  };
  const library=new NoteLibrary(root,new Set(),{},saved),host=root.querySelector('[data-note-rows]');
  const page={generation:'4',revision:'1',connection:library.client.generation};
  library.view='saved';library.category='';library.pageGeneration=page.generation;library.completePage=true;
  library.rowNodes=new Map();library.selected=new Set([board]);
  host.append(library.renderRow({id:board,revision:'1',name:'First Note'},0));
  const survivor=library.renderRow({id:saved,revision:'2',name:'Other Note'},0);
  host.append(survivor);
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


test('Closing Note for Flagship retires held Saved and Deleted pages before they can paint',()=>withRecordDom(async()=>{
  for(const view of ['saved','deleted']){
    const root=recordNode(),nodes=new Map();
    root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
    const library=new NoteLibrary(root,new Set(),{},saved);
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
    assert.equal(root.querySelector('[data-note-rows]').children.length,0);
    assert.equal(library.pageGeneration,null);
  }
}));

test('Note inline rename and category drop use revision-bound shared commands',()=>withRecordDom(async()=>{
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const destination='55555555-5555-4555-8555-555555555555';
  const row={id:board,name:'Original Note',revision:'1',category_id:saved};
  let generation=1,receipt;
  const sent=[];
  const library=new NoteLibrary(root,new Set(),{},saved);
  const packet=result=>({payload:JSON.stringify({version:2,result})});
  library.connect({connection:{connected:true},user:{id:'test'},async callWS(request){
    if(request.action==='status')return {state:'ready',error:null,connected:true};
    const args=JSON.parse(request.payload);sent.push(args);
    const model={product:'Note',generation:String(generation),policy_revision:'1'};
    if(args.op==='policy')return packet({collection,generation:model.generation,policy_revision:'1',group:null,role:null,aliases:{}});
    assert.equal(args.version,3);assert.equal(args.product,'Note');
    if(args.op==='categories')return packet({...model,counts:{active:'1',deleted:'0'},entries:[
      {id:saved,name:'Saved',active_count:row.category_id===saved?'1':'0'},
      {id:destination,name:'Destination',active_count:row.category_id===destination?'1':'0'},
    ]});
    if(args.op==='items')return packet({...model,entries:!args.category_id||args.category_id===row.category_id?[{...row}]:[],next_cursor:null});
    if(args.op==='prepare'){
      assert.equal(args.policy_revision,'1');
      assert.equal(args.arguments.identity,row.id);assert.equal(args.arguments.revision,row.revision);
      return packet({token:{collection_id:collection,sequence:String(generation),nonce},confirmation_required:false});
    }
    if(args.op==='reconcile')return packet(receipt);
    assert.equal(args.op,'execute');
    row.revision=String(++generation);
    if(args.command==='rename')row.name=args.arguments.name;
    else{assert.equal(args.command,'move');row.category_id=args.arguments.category_id;}
    receipt={generation:String(generation),references:[[board,row.revision]],affected:null};
    if(args.command==='move')throw Error('lost response');
    return packet(receipt);
  }},()=>null);
  const find=selector=>root.querySelector(selector);
  const item=()=>find('[data-note-rows]').children[0];
  await library.refresh('saved',saved);
  item().children[3].click();
  item().children[0].children[0].value='Cancelled name';
  item().children[0].children[1].click();
  assert.equal(item().children[0].textContent,'Original Note');
  assert.equal(item().children[3].focused,true);
  item().children[3].focused=false;
  item().children[3].click();
  let escapeHandled=false;
  item().children[0].children[0].value='Escaped name';
  item().children[0].onkeydown({key:'Escape',preventDefault(){escapeHandled=true;},stopPropagation(){}});
  assert.equal(escapeHandled,true);
  assert.equal(item().children[0].textContent,'Original Note');
  assert.equal(item().children[3].focused,true);
  assert.equal(sent.filter(args=>args.op==='execute').length,0);
  item().children[3].click();
  const form=item().children[0];
  form.children[0].value='Renamed Note';
  await form.onsubmit({preventDefault(){}});
  assert.equal(item().children[0].textContent,'Renamed Note');
  assert.equal(item().children[3].focused,true,'Verified refresh returns focus to the renamed row action.');
  const externalFocus=recordNode();
  root.getRootNode=()=>({activeElement:null});
  root.ownerDocument={activeElement:externalFocus};
  item().children[3].click();
  const secondForm=item().children[0];
  secondForm.children[0].value='Final Note';
  await secondForm.onsubmit({preventDefault(){}});
  assert.equal(item().children[0].textContent,'Final Note');
  assert.equal(item().children[3].focused,undefined,'Verified refresh must leave external focus in place.');
  const transfer={setData(){}};let prevented=false;
  item().ondragstart({dataTransfer:transfer,preventDefault(){assert.fail('Saved row must be draggable');}});
  assert.equal(find('[data-note-drop-targets]').hidden,false);
  const [source,target]=find('[data-note-drop-targets]').children;
  source.ondragover({dataTransfer:transfer,preventDefault(){assert.fail('Same-category drop must not be admitted');}});
  target.ondragover({dataTransfer:transfer,preventDefault(){prevented=true;}});
  assert.equal(prevented,true);
  await target.ondrop({preventDefault(){}});
  assert.equal(find('[data-note-outcome]').hidden,false);
  await find('[data-note-outcome]').click();
  assert.equal(find('[data-note-rows]').children.length,0);
  await library.refresh('saved',destination);
  assert.equal(item().children[0].textContent,'Final Note');
  assert.deepEqual(find('[data-note-category]').children.map(option=>option.textContent),['All categories (1)','Saved (0)','Destination (1)']);
  assert.deepEqual(sent.filter(args=>args.op==='execute').map(args=>args.command),['rename','rename','move']);
}));
