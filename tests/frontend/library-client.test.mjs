import test from 'node:test';
import {browserUser} from './library-session.mjs';
import assert from 'node:assert/strict';
import {admitLibraryBoardPage,LibraryClient,libraryError,openLibraryPresentation,readLibraryBoardProjection,readVerifiedLibraryBoard,verifyLibraryPresentation} from '../../custom_components/vestahome/frontend/library-client.js';

const id='00000000-0000-4000-8000-000000000001';
const receipt={collection_id:id,sequence:'9007199254740993',nonce:'00000000-0000-4000-8000-000000000002'};
const committed={status:'committed',generation:'9007199254740994',references:[{id,revision:'1'}],affected:null};

for(const product of [null,'Note'])test(`${product??'Flagship'} sends the exact visible Board revision and stops on a stale reply`,async()=>{
  const client=new LibraryClient(new Set(['Blank']),product);
  client.owned=true;
  let reads=0;
  client.readRequest=async request=>{
    reads++;
    assert.equal(request.op,'get');
    assert.equal(request.identity,id);
    assert.equal(request.expected_revision,'9');
    assert.equal(request.product??null,product);
    throw libraryError('stale_revision');
  };
  await assert.rejects(readVerifiedLibraryBoard(client,{id,revision:'9'},()=>{}, {preview:true}),{code:'stale_revision'});
  assert.equal(reads,1);
});

test('Opening a Board window rejects a policy generation older than its displayed proof',async()=>{
  const authority={collection:id,policy_revision:'2',generation:'9007199254740994'};
  const ownedPolicy=async()=>({...authority,generation:'9007199254740993'});
  await assert.rejects(openLibraryPresentation({ownedPolicy},()=>{},authority),{code:'stale_page'});
});

test('Flagship refuses a typed Note page even when it is empty and has no cursor',async()=>{
  const client=new LibraryClient(new Set(['Blank']));
  client.readRequest=async()=>({product:'Note',generation:'9',entries:[],next_cursor:null});
  await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
});

for(const product of [null,'Note'])test(`${product??'Flagship'} sends and enforces the same category page budget`,async()=>{
  const client=new LibraryClient(new Set(['Blank']),product);
  const entry={id,revision:'1',name:'Folder',category_id:null};
  let entries=[entry],sent;
  client.readRequest=async request=>{sent=request;return {generation:'9',entries,next_cursor:null,...(product?{product}:{})};};
  assert.equal((await client.page('page_categories',{limit:1})).entries.length,1);
  assert.equal(sent.limit,1);
  entries=[entry,{...entry,id:receipt.nonce}];
  await assert.rejects(client.page('page_categories',{limit:1}),{code:'invalid_library_response'});
  client.readRequest=()=>assert.fail('Invalid limits must fail before transport');
  for(const limit of [0,65,true,null,'1'])for(const op of ['page_items','page_categories'])
    await assert.rejects(client.page(op,{limit}),{code:'invalid_library_request'});
});

for(const product of [null,'Note'])test(`${product??'Flagship'} checks observed Board membership and authority before recovery adoption`,async()=>{
  const client=new LibraryClient(new Set(['Blank']),product);
  const authority={collection:id,policy_revision:'2'},category=receipt.nonce;
  const page={product,generation:'9',policy_revision:'2',observation:authority,
    entries:[{id,category_id:category,trashed:false}]};
  let reply=page,restorations=0;
  client.page=async()=>reply;
  client.ownedWriter.restoreOriginal=()=>restorations++;
  const read=(check=()=>{})=>client.boardObservationPage(category,authority,{},check);
  reply={...page,next_cursor:{collection_id:category}};
  await assert.rejects(read(),{code:'connected_unauthorized'});
  reply={...page,entries:[{id,category_id:id,trashed:false}]};
  await assert.rejects(read(),{code:'stale_page'});
  reply={...page,entries:[{id,category_id:category,trashed:true}]};
  await assert.rejects(read(),{code:'stale_page'});
  reply=page;
  let checks=0;
  await assert.rejects(read(()=>{if(++checks===2)throw libraryError('owned_cancelled');}),{code:'owned_cancelled'});
  assert.equal(restorations,0);
  assert.equal(await read(),page);
  assert.equal(restorations,1);
});

for(const product of [null,'Note'])test(`${product??'Flagship'} retains an uncertain original only under its reviewed actor and collection`,async()=>{
  const client=new LibraryClient(new Set(['Blank']),product);
  const connection={},calls=[];
  let collection=id;
  const browser={connection,user:{id:'first'},async callWS(envelope){
    const {op}=JSON.parse(envelope.payload);calls.push(op);
    if(op==='execute')throw Error('Synthetic reply loss');
    const result=op==='policy'?{collection,generation:'1',policy_revision:'1',group:null,role:null,aliases:{}}
      :{confirmation_required:false,token:{collection_id:collection,sequence:'1',nonce:receipt.nonce}};
    return {payload:JSON.stringify({version:2,result})};
  }};
  const connect=user=>{client.connect({...browser,user:{id:user}});client.owned=true;};
  connect('first');
  await assert.rejects(client.mutate('delete',{identity:id,revision:'1'}));
  const original=client.pending;
  assert.equal(original.phase,'unknown');
  collection=receipt.nonce;
  await client.ownedPolicy();
  assert.equal(client.pending,null);
  collection=id;
  connect('replacement');await client.ownedPolicy();
  assert.equal(client.pending,null);
  connect('first');await client.ownedPolicy();
  assert.equal(client.pending,original);
  assert.equal(calls.filter(op=>op==='execute').length,1);
});

test('A collection change during Board review removes only the unsent reservation',async()=>{
  const client=new LibraryClient(new Set(['Blank']));
  const started=deferred(),approved=deferred();
  let collection=id;
  client.connect({connection:{},user:{id:'reviewer'},async callWS(envelope){
    const {op}=JSON.parse(envelope.payload);
    assert.notEqual(op,'execute');
    const result=op==='policy'?{collection,generation:'1',policy_revision:'1',group:null,role:null,aliases:{}}
      :{confirmation_required:true,token:{collection_id:collection,sequence:'1',nonce:receipt.nonce}};
    return {payload:JSON.stringify({version:2,result})};
  }});
  client.owned=true;
  client.confirmOwnedChange=()=>{started.resolve();return approved.promise;};
  const write=client.mutate('delete',{identity:id,revision:'1'});
  await started.promise;
  assert.equal(client.pending.phase,'prepared');
  collection=receipt.nonce;await client.ownedPolicy();
  assert.equal(client.pending,null);
  approved.resolve(true);
  await assert.rejects(write,{code:'stale_generation'});
  collection=id;await client.ownedPolicy();
  assert.equal(client.pending,null);
});

for(const product of [null,'Note'])test(`${product??'Flagship'} cannot adopt a superseded policy reply into recovery scope`,async()=>{
  const client=new LibraryClient(new Set(['Blank']),product),entered=deferred(),release=deferred();
  client.connect({connection:{},user:{id:'reviewer'},async callWS(envelope){
    const {category_permissions:held}=JSON.parse(envelope.payload);
    if(held){entered.resolve();await release.promise;}
    const result={collection:held?id:receipt.nonce,generation:'1',policy_revision:'1',group:null,role:null,aliases:{}};
    if(held)result.manage_categories=true;
    return {payload:JSON.stringify({version:2,result})};
  }});
  client.owned=true;
  const opening=client.ownedPolicy(true,()=>{});
  await entered.promise;
  try{
    await client.ownedPolicy(false,null,'saved-move-policy',true);
    assert.equal(client.originalCollection,receipt.nonce);
  }finally{release.resolve();}
  await assert.rejects(opening,{code:'stale_generation'});
  assert.equal(client.originalCollection,receipt.nonce);
});

for(const product of [null,'Note'])test(`${product??'Flagship'} Board metadata can arrive while an exact preview is held`,async()=>{
  const client=new LibraryClient(new Set(['Blank']),product);
  const started=deferred(),release=deferred();
  const requests=[];
  client.connect({connection:{},async callWS(envelope){
    const {op}=JSON.parse(envelope.payload);requests.push(op);
    if(op==='get_boards'){started.resolve();await release.promise;}
    return {payload:JSON.stringify({version:2,result:{op}})};
  }});
  client.owned=true;
  let retired=false;
  const preview=client.readRequest(product?{version:2,product,op:'get_boards'}:{op:'get_boards'},()=>{
    if(retired)throw libraryError('owned_cancelled');
  });
  await started.promise;
  try{
    const request=product?{version:2,product,op:'items'}:{op:'page_items'};
    const metadata=client.readRequest(request,()=>{});
    assert.deepEqual(requests,['get_boards','items']);
    assert.deepEqual(await metadata,{op:'items'});
  }finally{
    retired=true;
    release.resolve();
    await assert.rejects(preview,{code:'owned_cancelled'});
  }
});

test('Product switch drains shared metadata without waiting for the other product preview',async()=>{
  const heldMetadata=deferred(),heldPreview=deferred(),requests=[];
  const clients=[new LibraryClient(new Set(['Blank'])),new LibraryClient(new Set(['Blank']),'Note')];
  const hass={connection:{},async callWS(envelope){
    const {op,product}=JSON.parse(envelope.payload);
    requests.push([op,product]);
    if(op==='get_boards')await heldPreview.promise;
    if(op==='items'&&!product)await heldMetadata.promise;
    return {payload:JSON.stringify({version:2,result:{op,product}})};
  }};
  for(const client of clients){client.connect(hass);client.owned=true;}
  const [flagship,note]=clients,check=()=>{};
  const preview=flagship.readRequest({op:'get_boards'},check);
  const previewRetired=assert.rejects(preview,{code:'owned_cancelled'});
  const outgoing=flagship.readRequest({op:'page_items'},check);
  const replacement=note.readRequest({version:2,product:'Note',op:'items'},check);
  try{
    assert.deepEqual(requests,[['get_boards',undefined],['items',undefined]]);
    flagship.cancelReads();
    await assert.rejects(outgoing,{code:'owned_cancelled'});
    assert.equal(requests.length,2);
    heldMetadata.resolve();
    assert.deepEqual(await replacement,{op:'items',product:'Note'});
    assert.deepEqual(requests.at(-1),['items','Note']);
  }finally{
    heldMetadata.resolve();heldPreview.resolve();
    await Promise.allSettled([replacement,previewRetired,outgoing]);
  }
});

for(const product of [undefined,'Note'])test('Rotation name review uses the metadata lane for '+(product??'Flagship'),async()=>{
  const held=deferred(),requests=[],client=new LibraryClient(new Set(),product);
  client.connect({connection:{},async callWS(envelope){
    const request=JSON.parse(envelope.payload);
    requests.push(request);
    if(request.op==='rotation_get')await held.promise;
    return {payload:JSON.stringify({version:2,result:{}})};
  }});
  client.owned=true;
  const check=()=>{},preview=client.readRequest({version:2,op:'rotation_get',collection:id,identity:id,
    preview_revision:'1',policy_revision:'2'},check);
  try{
    const lookup={version:2,op:'rotation_find_name',collection:id,name:'Rotation',editing:null,revision:null,
      generation:'3',policy_revision:'2'};
    await client.readRequest(lookup,check);
    assert.deepEqual(requests.map(row=>row.op),['rotation_get','rotation_find_name']);
    assert.deepEqual(requests[1],product?{...lookup,product}:lookup);
  }finally{held.resolve();await preview;}
});

test('Note admits a bundled rail only at the Board page authority and generation',async()=>{
  const client=new LibraryClient(new Set(['Blank']),'Note');
  const requests=[];
  const row={id,category_id:null};
  const cursor={collection_id:id,generation:'9',identity:id,position:'1',scope:['items',null,false,'Note']};
  const rail={product:'Note',generation:'9',policy_revision:'1',entries:[],next_cursor:null};
  let categoryPage=rail;
  client.owned=true;
  client.readRequest=async request=>{
    requests.push(request);
    return {product:'Note',generation:'9',policy_revision:'1',entries:[row],next_cursor:null,
      ...(request.include_categories?{category_page:categoryPage}:{})};
  };
  const first=()=>client.page('page_items',{include_categories:true});
  assert.equal((await first()).category_page,rail);
  categoryPage={...rail,generation:'8'};
  await assert.rejects(first(),{code:'stale_page'});
  categoryPage={...rail,policy_revision:'2'};
  await assert.rejects(first(),{code:'connected_unauthorized'});
  const next=await client.page('page_items',{cursor,include_categories:true});
  assert.equal(next.category_page,undefined);
  assert.equal(requests.at(-1).include_categories,undefined);
});

test('Rotation source validation batches exact Note metadata and retires a late reply',async()=>{
  const client=new LibraryClient(new Set(['Blank']),'Note');
  const requests=[],started=deferred(),held=deferred();
  const policy={collection:id,generation:'9'};
  const other=receipt.nonce;
  let result={id,device_type:'Note',name:'Test',revision:'1',category_id:id,is_original:false,can_move:true,
    captured_utc:'2026-12-10T00:00:00Z',deleted_utc:null,trashed:false,
    ownership:{owner_group:null,creator_computer:null,lineage:id,private:false}},wait=false,retired=false;
  client.connect({connection:{},async callWS(envelope){
    const request=JSON.parse(envelope.payload);requests.push(request);
    if(wait){started.resolve();await held.promise;}
    const entries=request.identities.map(identity=>({...result,id:identity}));
    return {payload:JSON.stringify({version:2,result:{generation:'9',entries,remaining_ids:[]}})};
  }});
  client.owned=true;
  await client.validateRotationSources(['0fd4e1d3-afa4-5788-9408-0e1ca5c24eb2'],policy);
  assert.deepEqual(requests,[]);
  await client.validateRotationSources([id,id,other],policy);
  assert.deepEqual(requests,[{version:2,product:'Note',op:'get_boards',identities:[id,other],generation:'9',metadata_only:true}]);
  result={...result,trashed:true};
  await assert.rejects(client.validateRotationSources([id],policy),{code:'connected_unauthorized'});
  result={...result,trashed:false};
  wait=true;
  const read=client.validateRotationSources([id],policy,()=>{if(retired)throw libraryError('owned_cancelled');});
  await started.promise;retired=true;held.resolve();
  await assert.rejects(read,{code:'owned_cancelled'});
});

test('Note Rotation moves use the authenticated peer delta reader and their own move floor',async()=>{
  const category='00000000-0000-4000-8000-000000000002';
  const rows=[{id,revision:'2',category_id:category}];
  const client=new LibraryClient(new Set(['Blank']),'Note'),requests=[];
  client.connect({connection:{},async callWS(message){
    const request=JSON.parse(message.payload);requests.push(request);
    return {payload:JSON.stringify({version:2,result:{delta:{
      format:1,collection:id,base_generation:'9',generation:'10',policy_revision:'1',
      product:'Note',entries:[],category_order:null,moves:{kind:'rotations',rows},
    }}})};
  }});
  client.owned=true;
  const policy={collection:id,policy_revision:'1',generation:'10',move_floors:{rotations:'9',note_rotations:'10'}};
  assert.equal(await client.readPeerChanges(policy,'rotations','9',()=>{}),null);
  assert.equal(requests.length,0);
  policy.move_floors.note_rotations='9';
  assert.deepEqual(await client.readPeerChanges(policy,'rotations','9',()=>{}),{rows});
  assert.deepEqual(requests,[{version:2,op:'library_peer_delta',collection:id,policy_revision:'1',
    generation:'10',base_generation:'9',product:'Note',compact_moves:true}]);
});

for(const product of ['Flagship','Note'])test(`${product} verifies the same compact Board rename shape`,async()=>{
  const board={id,category_id:receipt.nonce,revision:'2',name:'New name',trashed:false};
  const policy={collection:id,policy_revision:'1',generation:'10',move_floors:{board_renames:'9',note_renames:'9'}};
  const delta={format:1,collection:id,policy_revision:'1',base_generation:'9',generation:'10',category_order:null,
    entries:[],board_renames:[board],...(product==='Note'?{product}:{})};
  const client=new LibraryClient(new Set(['Blank']),product);
  client.owned=true;
  client.readRequest=async request=>{
    assert.equal(request.op,'library_peer_delta');
    assert.equal(request.compact_moves,true);
    assert.equal(request.product,product==='Note'?product:undefined);
    return {delta};
  };
  assert.deepEqual(await client.readPeerChanges(policy,'boards','9',()=>{}),{renames:[board]});
  delta.board_renames=[{...board,message:{}}];
  assert.equal(await client.readPeerChanges(policy,'boards','9',()=>{}),null);
});

for(const product of ['Flagship','Note'])test(`${product} admits only frame-free edits in its scoped peer response`,async()=>{
  const board={id,category_id:receipt.nonce,revision:'2',name:'Edited name',trashed:false,
    captured_utc:'2026-12-01T12:00:00Z',position:0,tags:['NewTag']};
  const counts={active:'1',saved_active:'0',entries:{[receipt.nonce]:'1'}};
  const policy={collection:id,policy_revision:'1',generation:'10',move_floors:{board_edits:'9',note_edits:'9'}};
  const delta={format:1,collection:id,policy_revision:'1',base_generation:'9',generation:'10',category_order:null,
    entries:[],board_edits:[board],active_counts:counts,...(product==='Note'?{product}:{})};
  const client=new LibraryClient(new Set(['Blank']),product);
  client.owned=true;
  client.readRequest=async request=>{
    assert.equal(request.board_metadata,true);
    assert.equal(request.users_only,false);
    return {delta};
  };
  assert.deepEqual(await client.readPeerChanges(policy,'boards','9',()=>{},{usersOnly:false}),{edits:[board],counts});
  delta.board_edits=[{...board,message:{}}];
  assert.equal(await client.readPeerChanges(policy,'boards','9',()=>{},{usersOnly:false}),null);
});

test('Shared Library admission distinguishes stale data, authority loss, and retired navigation for both products',async()=>{
  const policy={collection:id,policy_revision:'1',generation:'9'};
  for(const product of [null,'Note']){
    const pages=[{generation:'9',...(product?{product,policy_revision:'1'}:{})}];
    const reader=closing=>({product,ownedPolicy:async()=>closing});
    assert.equal(await openLibraryPresentation(reader(policy),()=>{},policy),policy);
    await assert.rejects(openLibraryPresentation(reader(policy),()=>{},{...policy,policy_revision:'2'}),{code:'connected_unauthorized'});
    await verifyLibraryPresentation(reader(policy),policy,pages,()=>{});
    await assert.rejects(verifyLibraryPresentation(reader(policy),policy,[{...pages[0],generation:'10'}],()=>{}),{code:'stale_page'});
    const changed=product?[{...pages[0],policy_revision:'2'}]:pages;
    await assert.rejects(verifyLibraryPresentation(reader({...policy,policy_revision:'2'}),policy,changed,()=>{}),{code:'connected_unauthorized'});
  }
  const held=deferred();let closed=false;
  const pending=verifyLibraryPresentation({ownedPolicy:()=>held.promise},policy,[{generation:'9'}],()=>{
    if(closed)throw libraryError('owned_cancelled');
  });
  closed=true;held.resolve(policy);
  await assert.rejects(pending,{code:'owned_cancelled'});
  let reads=0;
  const reader={ownedPolicy:async()=>{reads++;return policy;}};
  await assert.rejects(openLibraryPresentation(reader,()=>{throw libraryError('owned_cancelled');}),{code:'owned_cancelled'});
  assert.equal(reads,0);
});

test('Board projection stops after retired category reads and rejects a stale catalog supplement',async()=>{
  const policy={collection:id,generation:'9',policy_revision:'1'};
  const held=deferred(),started=deferred();
  let retired=false,catalogReads=0;
  const check=()=>{if(retired)throw libraryError('owned_cancelled');};
  const client={ownedPolicy:async()=>policy};
  const layers={
    readPage:async()=>({generation:'9'}),
    readCategories:()=>{started.resolve();return held.promise;},
    readCatalog:async()=>{catalogReads++;return {originals:{generation:'8'}};},
  };
  const pending=readLibraryBoardProjection(client,policy,check,layers);
  await started.promise;
  retired=true;held.resolve({generation:'9'});
  await assert.rejects(pending,{code:'owned_cancelled'});
  assert.equal(catalogReads,0);
  retired=false;
  await assert.rejects(readLibraryBoardProjection(client,policy,check,layers),{code:'stale_page'});
  assert.equal(catalogReads,1);
  await assert.rejects(readLibraryBoardProjection(client,policy,check,{
    ...layers,readCategories:async()=>({generation:'10'}),
  }),{code:'stale_page'});
  client.ownedPolicy=async()=>({...policy,policy_revision:'2'});
  await assert.rejects(readLibraryBoardProjection(client,policy,check,{
    ...layers,readCategories:async()=>({generation:'10'}),
  }),{code:'connected_unauthorized'});
  assert.equal(catalogReads,1,'A stale category window does not request catalog payloads.');
});

for(const product of [undefined,'Note'])test(`${product??'Flagship'} projection adopts only the fallback Board window`,async()=>{
  const policy={collection:id,generation:'9',policy_revision:'1'};
  const page={product,generation:'9',policy_revision:'1',entries:[]};
  const cursor={identity:id};
  const reads=[];
  const result=await readLibraryBoardProjection({product,ownedPolicy:async()=>policy},policy,()=>{},{
    position:{cursor,backwards:true},
    async readPage(position){
      reads.push(position);
      if(position.cursor)throw libraryError('invalid_page_cursor');
      return page;
    },
    readCategories:async()=>page,
    readCatalog:async(admitted,window)=>{
      assert.equal(admitted,page);
      assert.equal(window.cursor,null);
      assert.equal(window.backwards,false);
      assert.equal(window.restarted,true);
    },
  });
  assert.deepEqual(reads,[{cursor,backwards:true},{cursor:null,backwards:false}]);
  assert.equal(result.page,page);
  assert.equal(result.categories,page);
  assert.equal(result.restarted,true);
});

test('Note board cursors require the active category, lifecycle, product and generation',async()=>{
  const other='00000000-0000-4000-8000-000000000002';
  const client=new LibraryClient(new Set(['Blank']),'Note');
  const cursor={collection_id:id,generation:'9',identity:other,position:'2',scope:['items',other,false,'Note']};
  const page={product:'Note',policy_revision:'1',generation:'9',entries:[{id:other}],next_cursor:cursor};
  let reply=page;
  client.readRequest=async()=>reply;
  assert.equal(await client.page('page_items',{category_id:other}),page);
  for(const changed of [{generation:'8'},{scope:['items',null,false,'Note']},
    {scope:['items',other,true,'Note']},{scope:['items',other,false,'Flagship']}]){
    reply={...page,next_cursor:{...cursor,...changed}};
    await assert.rejects(client.page('page_items',{category_id:other}),{code:'invalid_library_response'});
  }
  const policy={collection:id,policy_revision:'1',generation:'9'};
  await assert.rejects(verifyLibraryPresentation(client,policy,[{...page,next_cursor:{...cursor,collection_id:other}}],()=>{}),
    {code:'connected_unauthorized'});
  const reversed=Object.fromEntries(Object.entries(cursor).reverse());
  assert.throws(()=>admitLibraryBoardPage(page,new Set(),reversed,32),{code:'stale_page'});
});

test('Note stale continuations use the shared retry error and fence the category rail',async()=>{
  const client=new LibraryClient(new Set(['Blank']),'Note');
  const policy={collection:id,generation:'10',policy_revision:'1'};
  const cursor={collection_id:id,generation:'9',position:'2',identity:receipt.nonce,scope:['items',null,false,'Note']};
  const stale={product:'Note',status:'stale'};
  const current={product:'Note',generation:'10',policy_revision:'1',entries:[],next_cursor:null};
  const requests=[];
  client.readRequest=async request=>{
    requests.push(request);
    return request.cursor?stale:current;
  };
  await assert.rejects(readLibraryBoardProjection(client,policy,()=>{},{
    position:{cursor,backwards:true},
    readPage:position=>client.page('page_items',position),
    readCategories:async()=>assert.fail('Stale Boards must not change the category rail'),
  }),{code:'stale_page'});
  const result=await readLibraryBoardProjection(client,policy,()=>{},{
    readPage:position=>client.page('page_items',position),
    readCategories:async()=>current,
  });
  assert.equal(result.page,current);
  assert.deepEqual(requests.map(request=>[request.cursor,Boolean(request.backwards)]),[[cursor,true],[null,false]]);
  const categoryCursor={...cursor,position:'0',scope:['categories',null,false,'Note']};
  await assert.rejects(client.page('page_categories',{cursor:categoryCursor,limit:1}),{code:'stale_page'});
});

test('Note Saved and Deleted forward recent order through first reads and continuations',async()=>{
  const client=new LibraryClient(new Set(['Blank']),'Note');
  for(const trashed of [false,true]){
    const cursor={collection_id:id,generation:'9',identity:id,position:'63869212800000001',scope:['items-recent',null,trashed,'Note']};
    const page={product:'Note',policy_revision:'1',generation:'9',entries:[{id}],next_cursor:cursor};
    let sent;
    client.readRequest=async request=>{sent=request;return page;};
    await client.page('page_items',{trashed,recent:true});
    assert.equal(sent.recent,true);
    assert.equal(sent.include_details,true);
    assert.equal(sent.cursor,null);
    await client.page('page_items',{trashed,recent:true,cursor});
    assert.deepEqual(sent.cursor,cursor);
    await assert.rejects(client.page('page_items',{trashed}),{code:'invalid_library_response'});
  }
});

test('Owned board details use a bounded, correlated generation batch and freeze the input',async()=>{
  const held=deferred(),{client,calls}=harness(()=>held.promise);client.owned=true;
  const validations=[];client.validateItem=row=>validations.push(['item',row.id]);client.validateOriginal=row=>validations.push(['original',row.id]);
  const entries=[{id},{id:receipt.nonce,is_original:true}],pending=client.boardDetails(entries,'9');
  entries.reverse();held.resolve({version:2,result:{generation:'9',entries:[{id},{id:receipt.nonce,is_original:true}]}});
  assert.equal((await pending).length,2);
  assert.deepEqual(JSON.parse(calls[0].payload),{version:2,op:'get_boards',identities:[id,receipt.nonce],generation:'9',frame_format:'palette-runs-v1'});
  assert.deepEqual(validations,[['item',id],['original',receipt.nonce]]);
});

test('Connected Save reads the exact named Board once and rejects a superseded review page',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const entry={id,revision:'4',name:'Board',category_id:receipt.nonce,device_type:'Note',
    is_original:false,trashed:false,message:frame};
  const {client,calls}=harness(()=>({version:2,result:{generation:'9',entry}}));
  client.owned=true;client.product='Note';
  assert.deepEqual(await client.find('Board',null,'9'),entry);
  assert.equal(calls.length,1);
  assert.equal(JSON.parse(calls[0].payload).include_detail,true);
  await assert.rejects(client.find('Board',null,'8'),{code:'stale_page'});
  assert.equal(calls.length,2);
});

test('Board details expand a logical palette before preview admission',async()=>{
  const cells=btoa(String.fromCharCode(...Array(131).fill(0),1));
  let message={format:'palette-v1',palette:['Blank','A'],cells};
  const {client}=harness(()=>({version:2,result:{generation:'9',entries:[{id,message}]}}));
  client.owned=true;client.validateItem=()=>{};
  const [row]=await client.boardDetails([{id}],'9');
  assert.equal(row.message.bits.length,6);
  assert.equal(row.message.bits[5][21],'A');
  for(const bad of [
    {...message,palette:['Blank']},
    {...message,palette:['Blank','Blank']},
    {...message,cells:btoa(String.fromCharCode(...Array(45).fill(0)))}
  ]){
    message=bad;
    await assert.rejects(client.boardDetails([{id}],'9'),{code:'invalid_library_response'});
  }
});

test('Board details admit bounded palette runs and reject invalid runs for both products',async()=>{
  for(const [product,count] of [['Flagship',132],['Note',45]]){
    const encode=(...values)=>btoa(String.fromCharCode(...values));
    const good={format:'palette-runs-v1',palette:['Blank','A'],runs:encode(count-1,0,1,1)};
    let message=good;
    const {client}=harness(()=>({version:2,result:{generation:'9',entries:[{id,device_type:product,message}]}}));
    client.owned=true;client.product=product;client.values.add('A');client.validateItem=()=>{};
    const [row]=await client.boardDetails([{id}],'9');
    assert.equal(row.message.bits.flat().length,count);
    assert.equal(row.message.bits.flat().at(-1),'A');
    for(const runs of [encode(0,0,count,1),encode(count+1,0),encode(count-1,0),
      encode(count,2),encode(1,0,count-1,0),encode(count,0,1),good.runs+' ']){
      message={...good,runs};
      await assert.rejects(client.boardDetails([{id}],'9'),{code:'invalid_library_response'});
    }
  }
});

test('Note Board details admit Heart and reject Degree after unpacking',async()=>{
  let message={format:'palette-v1',palette:['Blank','Heart'],cells:btoa(String.fromCharCode(...Array(44).fill(0),1))};
  const {client,calls}=harness(()=>({version:2,result:{generation:'9',entries:[{id,device_type:'Note',message}]}}));
  client.owned=true;client.product='Note';client.values.add('Heart');client.values.add('Degree');
  const [row]=await client.boardDetails([{id}],'9');
  assert.equal(row.message.bits[2][14],'Heart');
  assert.equal(JSON.parse(calls[0].payload).product,'Note');
  message={...message,palette:['Blank','Degree']};
  await assert.rejects(client.boardDetails([{id}],'9'),{code:'invalid_library_response'});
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
    await assert.rejects(write.client.mutate('create',{name:'Candle',category_id:id}),{code:'connected_unauthorized'});
    await assert.rejects(write.client.reconcile(),{code:'connected_unauthorized'});
    await assert.rejects(write.client.readRequest({op:'execute'}),{code:'invalid_library_request'});assert.equal(write.calls.length,0);
  }finally{globalThis.setTimeout=timer;}
});

test('A connection replaced during read backoff cannot receive a stale read',async()=>{
  const timer=globalThis.setTimeout;let replacementCalls=0;
  const {client,calls}=harness(()=>{throw {code:'library_busy'};});
  globalThis.setTimeout=callback=>{client.connect({connection:{},callWS:()=>{replacementCalls++;assert.fail('No stale read.');}});queueMicrotask(callback);return 0;};
  try{await assert.rejects(client.page('page_items'),{code:'library_session_changed'});assert.equal(calls.length,1);assert.equal(replacementCalls,0);}
  finally{globalThis.setTimeout=timer;}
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

function ownedWriteHarness(product,handler){
  const calls=[],client=new LibraryClient(new Set(['Blank']),product);
  const policy={collection:id,generation:'9',policy_revision:'1',group:null,role:null,aliases:{}};
  client.connect({user:browserUser(),connection:{},async callWS(envelope){
    const request=JSON.parse(envelope.payload);calls.push(request);
    assert.equal(request.version,2);
    const value=request.op==='policy'?policy:await handler(request);
    return {payload:JSON.stringify({version:2,result:value})};
  }});
  client.owned=true;
  client.confirmOwnedChange=async()=>true;
  return {client,calls};
}

for(const product of [null,'Note'])for(const command of ['edit','purge_selected'])test(`${product??'Flagship'} ${command} binds the frozen request and recovers once without a resend`,async()=>{
  const gate=deferred(),bulk=command==='purge_selected';
  const original=bulk?{generation:'10',references:[],affected:2}:{generation:'10',references:[[id,'2']],affected:null};
  const {client,calls}=ownedWriteHarness(product,async request=>{
    if(request.op==='prepare'){await gate.promise;return {token:receipt,confirmation_required:bulk};}
    if(request.op==='direct'){await gate.promise;throw libraryError('library_unavailable');}
    if(request.op==='execute')throw libraryError('library_unavailable');
    if(bulk)assert.deepEqual(request.token,receipt);
    else assert.deepEqual([request.op,request.nonce,request.generation],['reconcile_direct',calls.find(row=>row.op==='direct').nonce,'9']);
    return original;
  });
  const args=bulk?{identities:[id,receipt.nonce],generation:'9'}:{identity:id,revision:'1',name:'Reviewed',category_id:receipt.nonce};
  const expected=structuredClone(args),operation=client.mutate(command,args);
  if(bulk){args.identities.pop();args.generation='10';}
  else{args.name='Later';args.revision='9';}
  gate.resolve();
  await assert.rejects(operation,{code:'library_unavailable'});
  await assert.rejects(client.mutate(command,expected),{code:'library_action_pending'});
  const outcome=await client.reconcile();
  assert.equal(outcome.status,'committed');
  assert.equal(outcome.affected,bulk?'2':null);
  const writes=calls.filter(request=>['prepare','execute','direct'].includes(request.op));
  assert.deepEqual(writes.map(row=>row.op),bulk?['prepare','execute']:['direct']);
  for(const request of writes)assert.deepEqual(request.arguments,expected);
  if(bulk)assert.equal(writes[1].token.sequence,receipt.sequence);
});

test('Owned rollback releases a reservation, while malformed, pending or expired replies retain it',async()=>{
  for(const code of ['invalid_deleted_selection','operation_expired','malformed']){
    const {client,calls}=ownedWriteHarness(null,request=>{
      if(request.op==='prepare')return {token:receipt,confirmation_required:true};
      if(request.op==='execute'&&code==='malformed')return {generation:'10',affected:0,references:[]};
      if(request.op==='reconcile'&&code==='malformed')return null;
      throw libraryError(code);
    });
    await assert.rejects(client.mutate('purge_selected',{identities:[id],generation:'9'}),{code:code==='malformed'?'invalid_library_response':code});
    assert.equal(client.unresolved,code!=='invalid_deleted_selection');
    if(code==='operation_expired')await assert.rejects(client.reconcile(),{code});
    if(code==='malformed'){
      assert.equal((await client.reconcile()).status,'pending');
      assert.equal(client.pending.phase,'unknown');
    }
    assert.equal(calls.filter(request=>request.op==='execute').length,1);
  }
});
