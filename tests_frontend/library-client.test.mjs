import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryClient,libraryError} from '../custom_components/vestahome/frontend/library-client.js';

const id='00000000-0000-4000-8000-000000000001';
const receipt={collection_id:id,sequence:'9007199254740993',nonce:'00000000-0000-4000-8000-000000000002'};
const committed={status:'committed',generation:'9007199254740994',references:[{id,revision:'1'}],affected:null};

test('Owned board details use a bounded, correlated generation batch and freeze the input',async()=>{
  const held=deferred(),{client,calls}=harness(()=>held.promise);client.owned=true;
  const validations=[];client.validateItem=row=>validations.push(['item',row.id]);client.validateOriginal=row=>validations.push(['original',row.id]);
  const entries=[{id},{id:receipt.nonce,is_original:true}],pending=client.boardDetails(entries,'9');
  entries.reverse();held.resolve({version:2,result:{generation:'9',entries:[{id},{id:receipt.nonce,is_original:true}]}});
  assert.equal((await pending).length,2);
  assert.deepEqual(JSON.parse(calls[0].payload),{version:2,op:'get_boards',identities:[id,receipt.nonce],generation:'9'});
  assert.deepEqual(validations,[['item',id],['original',receipt.nonce]]);
});

test('Board batch rejects malformed, reordered, stale or denied results without a partial result',async()=>{
  for(const mode of ['count','order','original','generation','denied']){
    const {client,calls}=harness(()=>{if(mode==='denied')throw {code:'unauthorized'};return {version:2,result:{generation:mode==='generation'?'10':'9',entries:mode==='count'?[]:[{id:mode==='order'?receipt.nonce:id,is_original:mode==='original'}]}};});
    client.owned=true;client.validateItem=()=>{};client.validateOriginal=()=>{};
    await assert.rejects(client.boardDetails([{id}],'9'),{code:mode==='denied'?'unauthorized':mode==='generation'?'stale_page':'invalid_library_response'});
    assert.equal(calls.length,1);assert.equal(client.unresolved,false);
  }
  const {client,calls}=harness(()=>assert.fail('Invalid requests must not reach HA.'));client.owned=true;
  for(const entries of [[],[{id},{id}],Array.from({length:17},()=>({id})),[{id:'bad'}]])await assert.rejects(client.boardDetails(entries,'9'),{code:'invalid_library_request'});
  assert.equal(calls.length,0);
});

test('Identical in-flight reads share one request but receive independent results, without retaining a cache',async()=>{
  const held=deferred(),{client,calls}=harness(()=>held.promise);
  const first=client.readRequest({op:'policy'}),second=client.readRequest({op:'policy'});
  assert.equal(calls.length,1);held.resolve({nested:{value:'original'}});
  const [left,right]=await Promise.all([first,second]);left.nested.value='changed';
  assert.equal(right.nested.value,'original');assert.equal(client.reads.size,0);
  await client.readRequest({op:'policy'});assert.equal(calls.length,2);
});

test('Retiring a view cancels queued reads and delivery without cancelling an admitted request',async()=>{
  const held=deferred(),{client,calls}=harness(request=>request.op==='policy'?held.promise:{items:[]});
  const first=client.readRequest({op:'policy'}),queued=client.readRequest({op:'rotation_items'});
  const checks=[assert.rejects(first,{code:'owned_cancelled'}),assert.rejects(queued,{code:'owned_cancelled'})];
  client.cancelReads();await Promise.all(checks);assert.equal(calls.length,1);assert.equal(client.busy,true);
  held.resolve({policy:'retired'});await client.waitForIdle();
  assert.deepEqual(await client.readRequest({op:'rotation_items'}),{items:[]});assert.equal(calls.length,2);
});

test('A retired guarded reader cannot dispatch after waiting behind an admitted exchange',async()=>{
  const held=deferred(),{client,calls}=harness(request=>request.op==='policy'?held.promise:{kind:request.op});let current=true;
  const first=client.readRequest({op:'policy'});
  const preview=client.readRequest({op:'rotation_get_batch'},()=>{if(!current)throw libraryError('owned_cancelled');});
  const rejected=assert.rejects(preview,{code:'owned_cancelled'}),foreground=client.readRequest({op:'rotation_items'});
  current=false;held.resolve({policy:true});await first;await rejected;
  assert.deepEqual(await foreground,{kind:'rotation_items'});assert.deepEqual(calls.map(call=>JSON.parse(call.payload).op),['policy','rotation_items']);
  assert.equal(client.reads.size,0);
});

test('Guarded and ordinary identical reads have independent retirement and cannot poison each other',async()=>{
  const held=deferred(),{client,calls}=harness(()=>held.promise);let current=true;
  const preview=client.readRequest({op:'policy'},()=>{if(!current)throw libraryError('owned_cancelled');});
  const rejected=assert.rejects(preview,{code:'owned_cancelled'}),ordinary=client.readRequest({op:'policy'});
  current=false;held.resolve({policy:'current'});await rejected;assert.deepEqual(await ordinary,{policy:'current'});
  assert.equal(calls.length,2);assert.equal(client.reads.size,0);assert.equal(client.busy,false);
  await assert.rejects(client.readRequest({op:'policy'},true),{code:'invalid_library_request'});
});

test('A guarded preview retired during busy backoff cannot dispatch its retry',async()=>{
  const timer=globalThis.setTimeout;let current=true,attempts=0;
  const {client,calls}=harness(()=>{attempts++;throw {code:'library_busy'};});
  globalThis.setTimeout=callback=>{current=false;queueMicrotask(callback);return 0;};
  try{await assert.rejects(client.readRequest({op:'rotation_get_batch'},()=>{if(!current)throw libraryError('owned_cancelled');}),{code:'owned_cancelled'});assert.equal(calls.length,1);assert.equal(attempts,1);assert.equal(client.reads.size,0);}
  finally{globalThis.setTimeout=timer;}
});

test('Raw rotation tab reads share admission with an overlapping Library read',async()=>{
  const held=deferred(),{client,calls}=harness(async request=>({version:2,result:request.op==='rotation_categories'?await held.promise:{kind:request.op}}));
  client.owned=true;
  const first=client.transport('request',{version:2,op:'rotation_categories'});
  const second=client.transport('request',{version:2,op:'rotation_items'});
  assert.equal(calls.length,1);held.resolve({kind:'categories'});
  assert.deepEqual(await first,{kind:'categories'});assert.deepEqual(await second,{kind:'rotation_items'});assert.equal(calls.length,2);
});

test('A queued read captures its operation and filters before yielding',async()=>{
  const held=deferred(),{client,calls}=harness(async request=>({version:2,result:request.op==='rotation_categories'?await held.promise:{kind:request.op}}));client.owned=true;
  const first=client.transport('request',{version:2,op:'rotation_categories'}),payload={version:2,op:'rotation_items',tags:['original']};
  const second=client.transport('request',payload);payload.op='execute';payload.tags.push('later');held.resolve({kind:'categories'});
  await Promise.all([first,second]);assert.equal(calls.length,2);
  const captured=JSON.parse(calls[1].payload);assert.equal(captured.op,'rotation_items');assert.deepEqual(captured.tags,['original']);
});

test('Initial metadata reads settle transient busy admission, with a bound and no write retry',async()=>{
  const timer=globalThis.setTimeout;globalThis.setTimeout=callback=>{queueMicrotask(callback);return 0;};
  try{
    let attempts=0;const {client,calls}=harness(()=>{if(++attempts<4)throw {code:'library_busy'};return {generation:'1',entries:[],next_cursor:null};});
    assert.deepEqual((await client.page('page_categories')).entries,[]);assert.equal(calls.length,4);
    const blocked=harness(()=>{throw {code:'library_busy'};});
    await assert.rejects(blocked.client.page('page_items'),{code:'library_busy'});assert.equal(blocked.calls.length,8);
    const denied=harness(()=>{throw {code:'unauthorized'};});
    await assert.rejects(denied.client.page('page_items'),{code:'unauthorized'});assert.equal(denied.calls.length,1);
    const write=harness(()=>{throw {code:'library_busy'};});
    await assert.rejects(write.client.mutate('create',{name:'Candle',category_id:id}),{code:'library_busy'});assert.equal(write.calls.length,1);
    await assert.rejects(write.client.readRequest({op:'execute'}),{code:'invalid_library_request'});assert.equal(write.calls.length,1);
  }finally{globalThis.setTimeout=timer;}
});

test('A connection replaced during read backoff cannot receive a stale read',async()=>{
  const timer=globalThis.setTimeout;let replacementCalls=0;
  const {client,calls}=harness(()=>{throw {code:'library_busy'};});
  globalThis.setTimeout=callback=>{client.connect({connection:{},callWS:()=>{replacementCalls++;assert.fail('No stale read.');}});queueMicrotask(callback);return 0;};
  try{await assert.rejects(client.page('page_items'),{code:'library_session_changed'});assert.equal(calls.length,1);assert.equal(replacementCalls,0);}
  finally{globalThis.setTimeout=timer;}
});

test('Saved batch deletion freezes exact identities and rejects mismatched or content-bearing receipts',async()=>{
  for(const mode of ['good','count','references']){
    const reply={...committed,references:mode==='references'?committed.references:[],affected:mode==='count'?'1':'2'};
    const {client,calls}=harness(request=>request.op==='prepare'?receipt:reply);const identities=[id,receipt.nonce],operation=client.mutate('delete_selected',{identities,generation:'9'});identities.reverse();
    if(mode==='good'){await operation;assert.equal(client.unresolved,false);}else{await assert.rejects(operation,{code:'invalid_library_response'});assert.equal(client.unresolved,true);}
    const execute=calls.map(call=>JSON.parse(call.payload)).find(request=>request.op==='execute');assert.deepEqual(execute.arguments.identities,[id,receipt.nonce]);
  }
});
function harness(handler){const calls=[],client=new LibraryClient(new Set(['Blank']));const hass={connection:{},async callWS(message){assert.equal(message.type,'vestahome/library');calls.push(structuredClone(message));const result=await handler(message.payload?JSON.parse(message.payload):message.action);return message.action==='request'?{payload:JSON.stringify(result)}:result;}};client.connect(hass);return {client,hass,calls};}
function deferred(){let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};}

test('Owned item pages validate a bounded category/count supplement in one exchange',async()=>{
  const categories={generation:'9',entries:[{id,name:'Folder',revision:'1',category_id:null,active_count:'3',deleted_count:'1'}],counts:{active:'3',deleted:'1',saved_active:'3',saved_deleted:'1'},next_cursor:null};
  let reply={generation:'9',entries:[],next_cursor:null,category_page:categories};
  const {client,calls}=harness(()=>({version:2,result:reply}));client.catalog=true;client.owned=true;
  assert.deepEqual((await client.page('page_items',{include_categories:true,users_only:true})).category_page,categories);
  assert.equal(calls.length,1);assert.equal(JSON.parse(calls[0].payload).include_categories,true);
  for(const invalid of [undefined,{}, {...categories,generation:'10'}, {...categories,counts:{...categories.counts,active:3}}, {...categories,entries:Array(65).fill(categories.entries[0])}]){
    reply={...reply,category_page:invalid};if(invalid===undefined)delete reply.category_page;
    await assert.rejects(client.page('page_items',{include_categories:true}),{code:'invalid_library_response'});
  }
  reply={...reply,category_page:null};assert.equal((await client.page('page_items',{include_categories:true})).category_page,null);
  const before=calls.length;
  for(const value of [null,1,'true'])await assert.rejects(client.page('page_items',{include_categories:value}),{code:'invalid_library_request'});
  await assert.rejects(client.page('page_categories',{include_categories:true}),{code:'invalid_library_request'});
  client.owned=false;await assert.rejects(client.page('page_items',{include_categories:true}),{code:'invalid_library_request'});assert.equal(calls.length,before);
});

test('Initial read can drain a previous request without retrying it or crossing a replaced connection',async()=>{
  for(const replace of [false,true]){
    const held=deferred(),{client,calls}=harness(()=>held.promise);
    const first=client.status();let drained=false;
    const waiting=client.waitForIdle().then(()=>{drained=true;});
    await Promise.resolve();assert.equal(drained,false);assert.equal(calls.length,1);
    if(replace)client.connect({connection:{},callWS:()=>assert.fail('A stale waiter cannot send on the new connection')});
    const rejected=replace?assert.rejects(waiting,{code:'library_session_changed'}):waiting;
    const firstResult=replace?assert.rejects(first,{code:'library_session_changed'}):first;
    held.resolve({state:'ready',error:null});await firstResult;await rejected;
    assert.equal(calls.length,1);assert.equal(client.busy,false);
  }
});

test('Initial status waits through a second admitted request and never replays a server-rejected read',async()=>{
  const first=deferred(),second=deferred();let reads=0;
  const {client,calls}=harness(()=>++reads===1?first.promise:reads===2?second.promise:{state:'ready',error:null});
  const active=client.status(),follow=active.then(()=>client.status()),opening=client.statusWhenIdle(()=>{});
  first.resolve({state:'ready',error:null});await active;
  for(let tick=0;tick<12&&calls.length<2;tick++)await Promise.resolve();
  assert.equal(calls.length,2);second.resolve({state:'ready',error:null});await follow;await opening;
  assert.equal(calls.length,3);assert.ok(calls.every(call=>call.action==='status'));
  const blocked=harness(()=>{throw {code:'library_busy'};});
  await assert.rejects(blocked.client.statusWhenIdle(()=>{}),{code:'library_busy'});assert.equal(blocked.calls.length,1);
});

test('Reverse page requests and returned previous cursors retain strict generation scope and shape admission',async()=>{
  for(const catalog of [false,true]){
    const cursor={collection_id:id,generation:'9',scope:[catalog?'catalog-items':'items',null,false],position:'10',identity:id};
    let reply={generation:'9',entries:[],next_cursor:null,previous_cursor:cursor};const {client,calls}=harness(()=>reply);client.catalog=catalog;
    const page=await client.page('page_items',{cursor,backwards:true});assert.deepEqual(page.previous_cursor,cursor);assert.equal(JSON.parse(calls[0].payload).backwards,true);
    for(const change of [{generation:'8'},{position:'0'},{identity:'invalid'},{scope:[cursor.scope[0],id,false]},{scope:[cursor.scope[0],null,true]}]){
      reply={...reply,previous_cursor:{...cursor,...change}};await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
    }
  }
  const {client,calls}=harness(()=>assert.fail('Invalid reverse request reached transport'));
  for(const options of [{backwards:1},{backwards:'true',cursor:{}}])await assert.rejects(client.page('page_items',options),{code:'invalid_library_request'});
  await assert.rejects(client.page('page_categories',{backwards:false}),{code:'invalid_library_request'});assert.deepEqual(calls,[]);
});

test('Collection tail uses one reverse page request without inventing a cursor',async()=>{
  const {client,calls}=harness(()=>({generation:'9',entries:[],next_cursor:null,previous_cursor:null}));
  await client.page('page_items',{backwards:true,limit:32,category_id:id});
  assert.deepEqual(JSON.parse(calls[0].payload),{op:'page_items',backwards:true,limit:32,category_id:id});
});

test('Saved details require canonical UTC and bounded category metadata without payloads',async()=>{
  const entry={id,name:'Board',revision:'1',category_id:id,captured_utc:'2026-01-01T00:00:00.123456Z',category_name:'Saved'};let reply={generation:'1',entries:[entry],next_cursor:null};const {client,calls}=harness(()=>reply);
  await client.page('page_items',{include_details:true});assert.equal(JSON.parse(calls[0].payload).include_details,true);
  for(const change of [{captured_utc:null},{captured_utc:'2026-02-30T00:00:00Z'},{captured_utc:'0000-01-01T00:00:00Z'},{captured_utc:'2026-01-01T00:00:00.000000Z'},{captured_utc:'2026-01-01T00:00:00+00:00'},{captured_utc:'2026-01-01T00:00:00.123Z'},{category_name:'x'.repeat(81)},{category_name:null},{message:{bits:[]}}]){reply={...reply,entries:[{...entry,...change}]};await assert.rejects(client.page('page_items',{include_details:true}),{code:'invalid_library_response'});}
});

test('Saved detail flags reject malformed or wrong-view requests before transport',async()=>{
  const {client,calls}=harness(()=>assert.fail('No malformed detail request'));
  for(const include_details of [null,0,1,'true',[]])await assert.rejects(client.page('page_items',{include_details}),{code:'invalid_library_request'});
  await assert.rejects(client.page('page_categories',{include_details:false}),{code:'invalid_library_request'});
  client.catalog=true;await assert.rejects(client.page('page_items',{include_details:true}),{code:'invalid_library_request'});assert.deepEqual(calls,[]);
});

test('Deleted details admit bounded archived category metadata for originals and saved boards, never message payloads',async()=>{
  for(const catalog of [false,true]){
    let entry={id,name:'Deleted board',revision:'1',category_id:id,category_name:'Archived category',...(catalog?{is_original:true}:{})};
    const {client,calls}=harness(()=>({generation:'9',entries:[entry],next_cursor:null}));client.catalog=catalog;
    const result=await client.page('page_items',{trashed:true,include_details:true});assert.equal(result.entries[0].category_name,'Archived category');assert.equal(JSON.parse(calls[0].payload).include_details,true);
    for(const change of [{category_name:null},{category_name:'x'.repeat(81)},{message:{bits:[]}}]){entry={...entry,...change};await assert.rejects(client.page('page_items',{trashed:true,include_details:true}),{code:'invalid_library_response'});}
  }
});

test('Saved-only pages use distinct cursor scopes and reject originals in a projected item page',async()=>{
  for(const op of ['page_items','page_categories']){
    const item=op==='page_items',entry={id,name:'Saved board',revision:'1',category_id:item?id:null,...(item?{is_original:false}:{})};
    const cursor={collection_id:id,generation:'9',scope:['catalog-user-'+(item?'items':'categories'),null,false],position:item?'1':'0',identity:id};
    let reply={generation:'9',entries:[entry],next_cursor:cursor};const {client,calls}=harness(()=>reply);client.catalog=true;
    const page=await client.page(op,{users_only:true,limit:1});assert.deepEqual(page.next_cursor,cursor);assert.equal(JSON.parse(calls[0].payload).users_only,true);
    await assert.rejects(client.page(op),{code:'invalid_library_response'});
    reply={...reply,next_cursor:{...cursor,scope:[item?'catalog-items':'catalog-categories',null,false]}};
    await assert.rejects(client.page(op,{users_only:true}),{code:'invalid_library_response'});
    if(item){reply={generation:'9',entries:[{...entry,is_original:true}],next_cursor:null};await assert.rejects(client.page(op,{users_only:true}),{code:'invalid_library_response'});}
  }
});

test('Projection flags require exact booleans and catalog capability before any transport work',async()=>{
  const {client,calls}=harness(()=>assert.fail('No malformed projection request'));
  for(const catalog of [false,true]){client.catalog=catalog;for(const flag of [null,0,1,'true',[],...(catalog?[]:[false,true])])await assert.rejects(client.page('page_items',{users_only:flag}),{code:'invalid_library_request'});}
  assert.deepEqual(calls,[]);
});

test('Atomic saved edit freezes both fields and explicitly retries only its original token after reply loss',async()=>{
  const gate=deferred();let executions=0;
  const {client,calls}=harness(async request=>{if(request.op==='prepare'){await gate.promise;return receipt;}if(request.op==='reconcile')return {status:'pending'};if(executions++===0)throw new Error('synthetic reply loss');return committed;});
  const args={identity:id,revision:'1',name:'After',category_id:receipt.nonce},saving=client.mutate('edit',args);args.name='Later';args.category_id=id;gate.resolve();
  await assert.rejects(saving,{code:'library_unavailable'});assert.equal(client.unresolved,true);await client.reconcile();await client.retryOriginal();
  const attempts=calls.map(call=>JSON.parse(call.payload)).filter(request=>request.op==='execute');assert.deepEqual(attempts[0],attempts[1]);assert.deepEqual(attempts[0].arguments,{identity:id,revision:'1',name:'After',category_id:receipt.nonce});
});

test('Category continuation admits zero-based position for legacy and catalog generation checks',async()=>{
  for(const catalog of [false,true]){
    const prefix=catalog?'catalog-':'',entry={id,name:'First category',revision:'1',category_id:null};
    const cursor={collection_id:id,generation:'9',scope:[prefix+'categories',null,false],position:'0',identity:id};
    const first={generation:'9',entries:[entry],next_cursor:cursor};
    const {client,calls}=harness(request=>request.cursor?{...first,entries:[],next_cursor:null}:first);client.catalog=catalog;
    const page=await client.page('page_categories',{limit:1});assert.equal(page.next_cursor.position,'0');
    await client.page('page_categories',{limit:1,cursor:page.next_cursor});assert.deepEqual(JSON.parse(calls[1].payload).cursor,cursor);
  }
});

test('Cursor position keeps positive item ranks and canonical bounded category positions',async()=>{
  for(const catalog of [false,true])for(const op of ['page_items','page_categories']){
    const prefix=catalog?'catalog-':'',scope=prefix+(op==='page_items'?'items':'categories');
    let reply;const {client}=harness(()=>reply);client.catalog=catalog;
    for(const position of [0,true,null,'-1','01','9223372036854775808',...(op==='page_items'?['0']:[])]){
      reply={generation:'9',entries:[],next_cursor:{collection_id:id,generation:'9',scope:[scope,null,false],position,identity:id}};
      await assert.rejects(client.page(op,{limit:1}),{code:'invalid_library_response'});
    }
    reply={generation:'9',entries:[],next_cursor:{collection_id:id,generation:'9',scope:[scope,null,false],position:'9223372036854775807',identity:id}};
    assert.equal((await client.page(op)).next_cursor.position,'9223372036854775807');
  }
});

test('Counted category pages require canonical bounded decimal counters without rounding',async()=>{
  const base={generation:'1',entries:[{id,name:'Saved',revision:'1',category_id:null,active_count:'9007199254740993',deleted_count:'0'}],next_cursor:null,counts:{active:'9007199254740993',deleted:'0',saved_active:'9007199254740993',saved_deleted:'0'}};
  let reply=base;const {client}=harness(()=>reply);assert.equal((await client.page('page_categories',{include_counts:true})).counts.active,'9007199254740993');
  for(const value of [undefined,0,-1,'-1','01','9223372036854775808',true]){reply={...base,counts:{...base.counts,active:value}};await assert.rejects(client.page('page_categories',{include_counts:true}),{code:'invalid_library_response'});reply={...base,entries:[{...base.entries[0],active_count:value}]};await assert.rejects(client.page('page_categories',{include_counts:true}),{code:'invalid_library_response'});}
});

test('Bulk purge retry keeps the confirmed identity selection and original token after reply loss',async()=>{
  const gate=deferred();let attempts=0;const outcome={...committed,references:[],affected:'2'};
  const {client,calls}=harness(async request=>{if(request.op==='prepare'){await gate.promise;return receipt;}if(request.op==='reconcile')return {status:'pending'};if(attempts++===0)throw new Error('synthetic lost reply');return outcome;});
  const args={identities:[id,receipt.nonce],generation:'7'},saving=client.mutate('purge_selected',args);args.identities.length=0;args.generation='8';gate.resolve();await assert.rejects(saving,{code:'library_unavailable'});
  assert.equal(client.unresolved,true);await client.reconcile();assert.deepEqual(await client.retryOriginal(),outcome);
  const executions=calls.map(call=>JSON.parse(call.payload)).filter(request=>request.op==='execute');assert.deepEqual(executions[0],executions[1]);assert.deepEqual(executions[0].arguments,{identities:[id,receipt.nonce],generation:'7'});
});

test('Invalid Deleted selection releases the failed purge receipt without retrying or changing the review',async()=>{
  const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;throw {code:'invalid_deleted_selection'};});
  await assert.rejects(client.mutate('purge_selected',{identities:[id],generation:'7'}),{code:'invalid_deleted_selection'});assert.equal(client.unresolved,false);assert.equal(calls.length,2);
});

test('Library saves capture immutable arguments and exact 64-bit receipt counters',async()=>{
  const gate=deferred();const {client,calls}=harness(async request=>request.op==='prepare'?(await gate.promise,receipt):committed);
  const args={name:'Candle',category_id:id};const saving=client.mutate('create',args);args.name='Changed';gate.resolve();
  assert.deepEqual(await saving,committed);assert.equal(client.unresolved,false);
  const requests=calls.map(call=>JSON.parse(call.payload));assert.deepEqual(requests.map(request=>request.op),['prepare','execute']);
  assert.equal(requests[1].arguments.name,'Candle');assert.equal(requests[1].token.sequence,'9007199254740993');
});

test('Unknown save blocks new actions and explicit reconciliation never replays',async()=>{
  let lost=true;const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;if(request.op==='execute'&&lost)throw new Error('private upstream content');return committed;});
  await assert.rejects(client.mutate('delete',{identity:id,revision:'1'}),{code:'library_unavailable'});assert.equal(client.unresolved,true);
  await assert.rejects(client.mutate('create',{}),{code:'library_action_pending'});
  assert.equal((await client.reconcile()).status,'committed');assert.equal(client.unresolved,false);
  assert.deepEqual(calls.map(call=>JSON.parse(call.payload).op),['prepare','execute','reconcile']);
});

test('Pending reconciliation permits only explicit original-token retry',async()=>{
  let attempts=0;const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;if(request.op==='reconcile')return {status:'pending'};if(attempts++===0)throw {code:'library_busy'};return committed;});
  await assert.rejects(client.mutate('delete',{identity:id,revision:'1'}),{code:'library_busy'});
  await assert.rejects(client.retryOriginal(),{code:'library_action_pending'});
  await client.reconcile();await client.retryOriginal();
  const executions=calls.map(call=>JSON.parse(call.payload)).filter(request=>request.op==='execute');assert.deepEqual(executions[0],executions[1]);
});

test('Known conflict returns to editing while expired receipt never creates new work',async()=>{
  let code='stale_revision';const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;throw {code};});
  await assert.rejects(client.mutate('overwrite',{identity:id,revision:'1'}),{code:'stale_revision'});assert.equal(client.unresolved,false);
  code='operation_expired';await assert.rejects(client.mutate('delete',{identity:id,revision:'1'}),{code:'operation_expired'});assert.equal(client.unresolved,true);
  await assert.rejects(client.reconcile(),{code:'operation_expired'});await assert.rejects(client.mutate('delete',{}),{code:'library_action_pending'});
  assert.equal(calls.filter(call=>JSON.parse(call.payload).op==='prepare').length,2);
});

test('Connection replacement fences replies without forgetting uncertain execution',async()=>{
  const gate=deferred(),entered=deferred();const {client,hass}=harness(async request=>{if(request.op==='prepare')return receipt;entered.resolve();return gate.promise;});
  const saving=client.mutate('delete',{identity:id,revision:'1'});await entered.promise;
  assert.equal(client.pending.phase,'executing');client.disconnect();client.connect({...hass,connection:{}});gate.resolve(committed);
  await assert.rejects(saving,{code:'library_session_changed'});assert.equal(client.unresolved,true);
});

test('Payload-free pages reject malformed or rounded counters and oversized responses',async()=>{
  let reply={generation:'9007199254740993',entries:[{id,name:'Candle',revision:'1',category_id:id}],next_cursor:null};const {client}=harness(()=>reply);
  assert.equal((await client.page('page_items')).generation,'9007199254740993');
  reply={...reply,generation:9007199254740992};await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
  reply={...reply,generation:'0',entries:Array(65).fill(reply.entries[0])};await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
  reply='x'.repeat(262145);await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
});

test('One local admission with no queue; reconnect/status never retries a mutation',async()=>{
  const gate=deferred();const {client,hass,calls}=harness(()=>gate.promise);const pending=client.status();
  await assert.rejects(client.status(),{code:'library_busy'});client.connect(hass);assert.equal(calls.length,1);
  gate.resolve({state:'ready',error:null});assert.equal((await pending).state,'ready');assert.equal(calls.length,1);
});

const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
const review={original_id:id,catalog_revision:'1',overlay_revision:'2',generation:'9007199254740993',linked_id:null,linked_revision:null,target_id:null,message};

test('Catalog capability is explicit, reset on connection change and never inferred from item IDs',async()=>{
  let reply={state:'ready',error:null,catalog:true};const {client,hass}=harness(()=>reply);
  assert.equal(client.catalog,false);await client.status();assert.equal(client.catalog,true);
  client.connect(hass);assert.equal(client.catalog,true);client.connect({...hass,connection:{}});assert.equal(client.catalog,false);
  reply={state:'ready',error:null,catalog:'true'};await assert.rejects(client.status(),{code:'invalid_library_response'});
  reply={state:'ready',error:null};await client.status();assert.equal(client.catalog,false);
});

test('Catalog pages admit typed mixed identities and only matching catalog cursor scopes',async()=>{
  let reply={generation:'1',entries:[{id,name:'Candle',revision:'2',category_id:id,is_original:true}],next_cursor:{collection_id:id,generation:'1',position:'1',identity:id,scope:['catalog-items',id,false]}};
  const {client}=harness(()=>reply);client.catalog=true;
  assert.equal((await client.page('page_items',{category_id:id})).entries[0].is_original,true);
  for(const scope of [['items',id,false],['catalog-categories',id,false],['catalog-items',null,false],['catalog-items',id,true]]){reply.next_cursor.scope=scope;await assert.rejects(client.page('page_items',{category_id:id}),{code:'invalid_library_response'});}
  reply.next_cursor=null;delete reply.entries[0].is_original;await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
});

test('Original point reads and reviews reject mixed ownership, invalid links, counters and boards',async()=>{
  const original={id,name:'Candle',revision:'2',category_id:id,is_original:true,device_type:'Flagship',message,hidden:false,purged:false,replacement_id:null};
  let reply=original;const {client,calls}=harness(()=>reply);client.catalog=true;
  assert.equal((await client.detail({id,is_original:true})).id,id);assert.equal(JSON.parse(calls[0].payload).op,'get_original');
  reply={...original,device_type:'Note'};await assert.rejects(client.get(id,'get_original'),{code:'invalid_library_response'});
  reply={...original,is_original:false};await assert.rejects(client.get(id,'get_original'),{code:'invalid_library_response'});
  reply={...original,hidden:false,purged:true};await assert.rejects(client.get(id,'get_original'),{code:'invalid_library_response'});
  reply=review;assert.equal((await client.originalReview('Candle',true)).generation,'9007199254740993');
  for(const change of [{generation:9007199254740992},{linked_revision:'1'},{target_id:id},{message:{...message,bits:[]}}]){reply={...review,...change};await assert.rejects(client.originalReview(id),{code:'invalid_library_response'});}
  reply=null;assert.equal(await client.originalReview('Not bundled',true),null);await assert.rejects(client.originalReview(id),{code:'invalid_library_response'});
});

test('Captured catalog replacement survives lost reply with the same review, draft and token',async()=>{
  let attempts=0;const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;if(request.op==='reconcile')return {status:'pending'};if(attempts++===0)throw new Error('lost reply');return committed;});
  client.catalog=true;const args={review:structuredClone(review),message:structuredClone(message)};
  await assert.rejects(client.mutate('replace_original',args),{code:'library_unavailable'});args.review.generation='0';args.message.bits[0][0]='Changed';
  await client.reconcile();await client.retryOriginal();const executions=calls.map(call=>JSON.parse(call.payload)).filter(request=>request.op==='execute');assert.deepEqual(executions[0],executions[1]);assert.equal(executions[1].arguments.review.generation,review.generation);assert.equal(executions[1].arguments.message.bits[0][0],'Blank');
});

test('Known catalog review and lifecycle failures release pending actions without automatic retry',async()=>{
  for(const code of ['stale_catalog_review','invalid_catalog_review','original_missing','original_gone','invalid_lifecycle','catalog_confirmation_required','catalog_reconciliation_required']){
    const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;throw {code};});
    await assert.rejects(client.mutate('hide_original',{identity:id,revision:'1',generation:'2'}),{code});assert.equal(client.unresolved,false);assert.equal(calls.length,2);
  }
});

test('Variant reads validate exact admitted colors, identity and ownership without mutations',async()=>{
  const colors=['Red','Orange','Yellow','Green','Blue','Violet','White','Black'];
  const original={id,name:'Color',revision:'2',category_id:id,is_original:true,device_type:'Flagship',message,hidden:false,purged:false,replacement_id:null,colors,color:'Blue',color_pattern:true};
  let reply=original;const {client,calls}=harness(()=>reply);client.catalog=true;
  assert.equal((await client.variant(id,'Blue')).color,'Blue');assert.deepEqual(JSON.parse(calls[0].payload),{op:'get_original_variant',identity:id,color:'Blue'});assert.equal(client.pending,null);
  for(const change of [{color:'Red'},{colors:colors.slice(1)},{colors:[...colors].reverse()},{color_pattern:'true'},{colors:[],color:'Blue'},{id:receipt.nonce},{is_original:false}]){reply={...original,...change};await assert.rejects(client.variant(id,'Blue'),{code:'invalid_library_response'});}
  const before=calls.length;for(const color of ['blue','Blank',null,true])await assert.rejects(client.variant(id,color),{code:'invalid_library_request'});client.catalog=false;await assert.rejects(client.variant(id,'Blue'),{code:'invalid_library_request'});assert.equal(calls.length,before);
});

test('Bundled recovery snapshot is bounded metadata with unique original identities and exact generation',async()=>{
  const base={generation:'9007199254740993',entries:[{id,name:'Candle',revision:'2',category_id:id,is_original:true}]};let reply=base;const {client,calls}=harness(()=>reply);client.catalog=true;
  assert.equal((await client.deletedOriginals()).entries[0].id,id);assert.deepEqual(JSON.parse(calls[0].payload),{op:'deleted_originals'});
  for(const change of [{generation:1},{entries:Array(31).fill(base.entries[0])},{entries:[base.entries[0],base.entries[0]]},{entries:[{...base.entries[0],is_original:false}]},{entries:[{...base.entries[0],message}]}]){reply={...base,...change};await assert.rejects(client.deletedOriginals(),{code:'invalid_library_response'});}
  client.catalog=false;const count=calls.length;await assert.rejects(client.deletedOriginals(),{code:'invalid_library_request'});assert.equal(calls.length,count);
});

test('Atomic recovery binds exact identities and count across lost replies and rejects ambiguous outcomes',async()=>{
  const affected={...committed,affected:'2',references:[]};let lost=true;const {client,calls}=harness(request=>{if(request.op==='prepare')return receipt;if(request.op==='execute'&&lost){lost=false;throw new Error('lost');}return affected;});
  const args={identities:[id,receipt.nonce],generation:'9'};await assert.rejects(client.mutate('restore_selected',args),{code:'library_unavailable'});args.identities.reverse();assert.equal(client.unresolved,true);
  assert.equal((await client.reconcile()).affected,'2');assert.equal(calls.filter(call=>JSON.parse(call.payload).op==='execute').length,1);assert.deepEqual(client.pending.descriptor.arguments.identities,[id,receipt.nonce]);
  for(const result of [{...affected,affected:null},{...affected,affected:'1'},{...affected,references:committed.references}]){const other=harness(request=>request.op==='prepare'?receipt:result).client;await assert.rejects(other.mutate('restore_selected',{identities:[id,receipt.nonce],generation:'9'}),{code:'invalid_library_response'});assert.equal(other.unresolved,true);await assert.rejects(other.reconcile(),{code:'invalid_library_response'});}
  const rejected=harness(request=>{if(request.op==='prepare')return receipt;throw {code:'invalid_recovery_selection'};}).client;await assert.rejects(rejected.mutate('restore_selected',{identities:[id],generation:'9'}),{code:'invalid_recovery_selection'});assert.equal(rejected.unresolved,false);
});
