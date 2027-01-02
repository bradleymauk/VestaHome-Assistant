import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryClient,readLibraryBoardWindow} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryPolicyWatch,watchLibraryWindow,reconcileBoardWindow} from '../../custom_components/vestahome/frontend/library-policy-watch.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

test('A retired deferred refresh cannot revoke a newer verified Library context',async()=>{
  for(const replacement of ['generation','session','closed','none']){
    let rejectRefresh,dirty=true,revoked=0;
    const authority={collection:'collection',policy_revision:'7'};
    const watcher=new LibraryPolicyWatch({current:()=>true,blocked:()=>false,contentBlocked:()=>dirty,
      read:async()=>({...authority,generation:'2'}),revoked:()=>revoked++,
      changed:()=>new Promise((_resolve,reject)=>rejectRefresh=reject)});
    watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});
    await read(watcher);dirty=false;watcher.poke();
    if(replacement==='closed')watcher.cancel();
    else if(replacement!=='none')watcher.start({epoch:1,session:replacement==='session'?2:1,scope:{generation:'2',authority}});
    rejectRefresh(Object.assign(Error('synthetic old refresh'),{code:'unavailable'}));
    await Promise.resolve();await Promise.resolve();
    assert.equal(revoked,replacement==='none'?1:0,replacement);
    watcher.cancel();
  }
});

test('Failure attribution distinguishes subscription closure, policy rejection and authority drift',async()=>{
  for(const mode of ['subscription','rejection','authority']){
    let hooks,retired;
    const authority={collection:'collection',policy_revision:'1'};
    const watcher=new LibraryPolicyWatch({current:()=>true,blocked:()=>false,
      read:async()=>{if(mode==='rejection')throw Object.assign(Error('not diagnostic content'),{code:'connected_unauthorized'});return {...authority,policy_revision:'2',generation:'1'};},
      revoked:value=>{retired=value;},subscribe:value=>{hooks=value;return {stop(){}};}});
    watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});
    if(mode==='subscription')hooks.closed('unavailable');else await read(watcher);
    assert.deepEqual(retired,mode==='subscription'?{phase:'subscription',reason:'unavailable'}:
      {phase:'policy',reason:mode==='authority'?'authority_changed':'connected_unauthorized'});
    watcher.cancel();
  }
});

test('Opt-in retirement diagnostics redact unknown labels and stay silent by default',t=>{
  const prior=Object.getOwnPropertyDescriptor(globalThis,'location'),debug=console.debug,rows=[];
  t.after(()=>{console.debug=debug;if(prior)Object.defineProperty(globalThis,'location',prior);else delete globalThis.location;});
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:''}});console.debug=(...args)=>rows.push(args);
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{client:{hass:{user:{is_admin:true}}}});
  Object.defineProperty(panel,'boardListRows',{set(){throw Error('fixture retirement boundary');}});
  const retire=()=>LibraryPanel.prototype.invalidateOwnedLibrary.call(panel,undefined,{phase:'private-phase',reason:'private-message'});
  assert.throws(retire,/fixture retirement boundary/);assert.deepEqual(rows,[]);
  globalThis.location.search='?vestahome_timing=1&vestahome_bulk_diagnostic=1';
  assert.throws(retire,/fixture retirement boundary/);
  assert.deepEqual(rows,[['VestaHome Library invalidation','phase','other','reason','other']]);
});

for(const mode of ['same-original','other-original','revoked'])test(`Production observation ${mode} preserves original recovery and fresh authority`,async()=>{
  const pending={},scope={generation:'1',authority:{collection:'collection',policy_revision:'7'}};let refreshes=0,validations=0,revoked=0;
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{library:{open:true},pageScope:scope,epoch:1,librarySession:1,workspace:{},
    client:{owned:true,busy:false,unresolved:true,pending,ownedPolicy:async()=>({generation:'2',collection:'collection',policy_revision:mode==='revoked'?'8':'7'})},
    bulkSequence:{inFlight:{pending:mode==='other-original'?{}:pending}},
    validateDeferredVisibility:async()=>{validations++;},refreshOwnedLibrary:async()=>{refreshes++;},invalidateOwnedLibrary(){revoked++;}});
  panel.watchOwnedLibrary();const watcher=panel.policyWatch;await watcher.poll(watcher.ticket,watcher.context);
  assert.equal(revoked,mode==='revoked'?1:0);assert.equal(refreshes,mode==='other-original'?1:0);assert.equal(validations,mode==='same-original'?1:0);
  if(mode==='same-original'){
    assert.equal(watcher.deferred.validated,true);
    // Normal original recovery owns the one refreshed projection and retires
    // the deferred old context before its work owner unlocks the surface.
    panel.working=true;panel.client.unresolved=false;panel.pageScope={...scope,generation:'2'};panel.watchOwnedLibrary();panel.working=false;watcher.poke();
    assert.equal(refreshes,0);assert.equal(watcher.deferred,null);
  }
  watcher.cancel();
});

async function clock(run) {
  const set=globalThis.setTimeout,clear=globalThis.clearTimeout,queue=new Map();let next=0;
  globalThis.setTimeout=fn=>{queue.set(++next,fn);return next;};
  globalThis.clearTimeout=id=>queue.delete(id);
  try {await run({queue,tick(){const [id,fn]=queue.entries().next().value;queue.delete(id);return fn();}});}
  finally {globalThis.setTimeout=set;globalThis.clearTimeout=clear;}
}

test('A generation advance during deferred validation retries and preserves authority checks',()=>clock(async c=>{
  const authority={collection:'collection',policy_revision:'7'},scope={generation:'1',authority};
  let hooks,advanced=true,revision='7',retired;
  const watcher=new LibraryPolicyWatch({read:async()=>({...authority,policy_revision:revision,generation:'3'}),
    current:()=>true,blocked:()=>false,contentBlocked:()=>true,changed:()=>{},revoked:reason=>{retired=reason;},
    validateDeferred:async()=>{if(advanced)throw {code:'stale_page'};},subscribe:options=>{hooks=options;return {stop(){},retry:()=>hooks.read()};}});
  watcher.start({epoch:1,session:1,scope});await hooks.read();
  assert.equal(retired,undefined);assert.equal(c.queue.size,1);
  advanced=false;await c.tick();await watcher.drain();assert.equal(watcher.deferred.validated,true);
  revision='8';await hooks.read();assert.equal(retired.reason,'authority_changed');watcher.cancel();
}));

test('One exhausted busy probe keeps the verified view; repeated failure closes it',()=>clock(async c=>{
  let revoked=0,busy=true;const scope={generation:'1',authority:{collection:'same',policy_revision:'2'}};
  let hooks;
  const watcher=new LibraryPolicyWatch({read:async()=>{if(busy)throw {code:'library_busy'};return {...scope,...scope.authority};},current:()=>true,blocked:()=>false,revoked:()=>revoked++,subscribe:value=>{hooks=value;return {stop(){},retry:()=>hooks.read()};}});
  watcher.start({epoch:1,session:1,scope});await hooks.read();assert.equal(revoked,0);assert.equal(c.queue.size,1);
  busy=false;await c.tick();await watcher.drain();assert.equal(revoked,0);assert.equal(c.queue.size,0);
  busy=true;await hooks.read();assert.equal(revoked,0);await c.tick();await watcher.drain();assert.equal(revoked,1);assert.equal(c.queue.size,0);
}));

test('One hundred reconnect/read-retirement cycles drain without stale revocation or timers',()=>clock(async c=>{
  let release,revoked=0;const authority={collection:'collection',policy_revision:'7'},watcher=new LibraryPolicyWatch({read:()=>new Promise(resolve=>release=resolve),current:()=>true,blocked:()=>false,revoked:()=>revoked++});
  for(let index=0;index<100;index++){
    watcher.start({epoch:index*2,session:index*2,scope:{generation:'1',authority}});assert.equal(c.queue.size,0);const old=read(watcher),finish=release;watcher.cancel();watcher.start({epoch:index*2+1,session:index*2+1,scope:{generation:'1',authority}});finish({generation:'2',...authority});await old;assert.equal(revoked,0);watcher.cancel();await watcher.drain();assert.equal(c.queue.size,0);assert.equal(watcher.reading,null);
  }
}));
function read(watcher){return watcher.poll(watcher.ticket,watcher.context);}

for(const note of [false,true]){
  const product=note?'Note':'Flagship';
  test(product+' validates visibility before deferring a drag or editor, and discards work from the previous group',async()=>{
    const authority={collection:'a',policy_revision:'1'},scope={authority,generation:'1'};
    for(const interaction of ['drag','edit']){
      let changes=0,checks=0,revoked=0,deny=false;
      const client={product,owned:true,hass:{user:{id:'first'}},generation:1,
        ownedPolicy:async()=>({...authority,generation:'2'}),
        async get(){checks++;if(deny)throw {code:'connected_unauthorized'};return {id:'private',trashed:false};}};
      const rows=[{id:'private'}];
      const panel=Object.assign(Object.create(LibraryPanel.prototype),{
        library:{open:true},epoch:1,librarySession:1,workspace:{isConnected:true},
        client,pageScope:scope,pageEntries:rows,refreshOwnedLibrary(){changes++;},
        invalidateOwnedLibrary(){revoked++;},
      });
      if(interaction==='drag')Object.defineProperty(panel,'drag',{value:{}});
      else panel.edit={open:true};
      const watcher=watchLibraryWindow(panel);
      await read(watcher);
      assert.equal(checks,1);assert.equal(changes,0);assert.equal(watcher.deferred.validated,true);
      deny=true;
      await read(watcher);assert.equal(revoked,1);assert.equal(changes,0);
      const stale=watchLibraryWindow(panel),held=Promise.withResolvers();
      client.ownedPolicy=()=>held.promise;
      const prior=read(stale);client.hass.user.id='second';
      held.resolve({...authority,policy_revision:'3'});await prior;
      assert.equal(revoked,1);assert.equal(changes,0);
      stale.cancel();
    }
  });

  for(const trashed of [false,true])test(product+' '+(trashed?'Deleted':'Saved')+' keeps scoped privacy and counts through 73 peer moves, then refills once for a stale cursor',async()=>{
    const id=n=>'11111111-1111-4111-8111-'+String(n).padStart(12,'0');
    const savedId=id(100),dest=id(101),authority={collection:id(102),policy_revision:'1'};
    const filters={category_id:null,recent:true,trashed,...(trashed?{}:{users_only:true})};
    const scope={authority,generation:'1',...filters},policy={...authority,generation:'74',move_floors:{[note?'notes':'boards']:'1'}};
    const client=new LibraryClient(new Set(),product);
    client.owned=client.catalog=true;
    const privacy=note?{private:true,can_delete:!trashed,can_restore:trashed,can_purge:false}
      :{ownership:{private:true,owner_group:id(110),creator_computer:'owner',lineage:id(111)}};
    const entries=Array.from({length:73},(_,i)=>({id:id(i),category_id:savedId,revision:'1',name:'Board '+i,
      category_name:'Saved',captured_utc:'2026-11-25T12:00:00Z',is_original:false,...privacy}));
    const usersOnly=note||!trashed;
    const anchor={collection_id:authority.collection,generation:'1',identity:id(63),position:'63869212800000001',
      scope:[usersOnly?'catalog-user-items-recent':'catalog-items-recent',null,trashed,product]};
    const first={generation:'1',...(note?{product,policy_revision:'1'}:{}),entries:entries.slice(0,64),next_cursor:anchor};
    let reads=0,refills=0,pages=0;
    client.readRequest=async request=>{
      if(request.op==='page_items'){
        pages++;
        assert.equal(request.recent,true);
        assert.equal(request.include_details,true);
        assert.deepEqual(request.cursor??null,pages===1?null:anchor);
        assert.equal(request.limit,64);
        assert.equal(request.users_only,usersOnly);
        assert.equal(request.include_permissions,note?true:undefined);
        return request.cursor?{...first,entries:entries.slice(64),next_cursor:null}:first;
      }
      reads++;
      assert.equal(request.op,'library_peer_delta');assert.equal(request.product,note?'Note':undefined);
      assert.equal(request.users_only,usersOnly);
      return {delta:{...authority,format:1,base_generation:'1',generation:'74',entries:[],category_order:null,
        ...(note?{product:'Note'}:{}),active_counts:{active:'73',saved_active:'0',entries:{[savedId]:'0',[dest]:'73'}},
        moves:{kind:'boards',rows:entries.map((row,i)=>({id:trashed?id(i+120):row.id,category_id:dest,revision:'2'}))}}};
    };
    const {entries:prior}=await readLibraryBoardWindow(client,{...filters,limit:64},()=>{},{...authority,generation:'1'},73);
    const options={client,scope,policy,check(){},category:null,savedId,trashed,cursors:[],
      categories:{generation:'1',counts:{active:'73',saved_active:'73'},entries:[{id:savedId,active_count:'73'},{id:dest,active_count:'0'}]},
      rows:()=>prior,adopt:({next})=>next,refill:()=>refills++};
    const result=await reconcileBoardWindow(options);
    assert.equal(result.entries.length,73);
    assert.ok(result.entries.every(row=>row.category_id===(trashed?savedId:dest)
      &&(note?row.private&&!Object.hasOwn(row,'ownership'):row.ownership.private&&!Object.hasOwn(row,'private'))));
    assert.deepEqual(result.categories.entries.map(entry=>entry.active_count),['0','73']);
    assert.equal(refills,0);
    await reconcileBoardWindow({...options,cursors:[{generation:'0',collection_id:authority.collection}]});
    assert.equal(pages,2);assert.equal(reads,1);assert.equal(refills,1);
    client.readRequest=async()=>first;
    await assert.rejects(client.page('page_items',{...filters,limit:64,recent:false}),{code:'invalid_library_response'});
  });
}

test('Idle or blocked policy watch schedules no periodic reads',()=>clock(async c=>{
  let busy=true,reads=0;const scope={generation:'1'};
  const watcher=new LibraryPolicyWatch({read:async()=>{reads++;return scope;},current:()=>true,blocked:()=>busy,revoked:()=>assert.fail('unchanged')});
  const context={epoch:1,session:1,scope};watcher.start(context);watcher.start({...context});assert.equal(c.queue.size,0);
  assert.equal(await read(watcher),false);assert.equal(reads,0);busy=false;await read(watcher);assert.equal(reads,1);assert.equal(c.queue.size,0);
  watcher.cancel();assert.equal(c.queue.size,0);
}));
test('Closed/reopened contexts ignore both late success and failure',()=>clock(async c=>{
  for(const reject of [false,true]){
    let finish,fail;const response=new Promise((resolve,no)=>{finish=resolve;fail=no;});let invalidations=0;
    const watcher=new LibraryPolicyWatch({read:()=>response,current:()=>true,blocked:()=>false,revoked:()=>invalidations++});
    const scope={generation:'1'};watcher.start({epoch:1,session:1,scope});const old=read(watcher);
    watcher.cancel();watcher.start({epoch:2,session:2,scope});
    if(reject)fail(Error('late'));else finish({generation:'2'});
    await old;assert.equal(invalidations,0);assert.equal(c.queue.size,0);watcher.cancel();
  }
}));
test('Changed policy revokes once without scheduling a read',()=>clock(async c=>{
  let calls=0;const watcher=new LibraryPolicyWatch({read:async()=>({generation:'2'}),current:()=>true,blocked:()=>false,revoked:()=>calls++});
  watcher.start({epoch:1,session:1,scope:{generation:'1'}});await read(watcher);assert.equal(calls,1);assert.equal(c.queue.size,0);
}));

test('A proven content change refreshes once; a busy action defers only content refresh, never authority retirement',()=>clock(async c=>{
  for(const authorityChanged of [false,true]){
    let finish,busy=false,refreshes=0,revocations=0;
    const authority={collection:'collection',policy_revision:'7'},watcher=new LibraryPolicyWatch({read:()=>new Promise(resolve=>{finish=resolve;}),current:()=>true,blocked:()=>busy,revoked:()=>revocations++,changed:()=>refreshes++});
    watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});const pending=read(watcher);busy=true;finish({generation:'2',collection:'collection',policy_revision:authorityChanged?'8':'7'});await pending;
    assert.equal(refreshes,0);assert.equal(revocations,authorityChanged?1:0);assert.equal(c.queue.size,0);
    if(!authorityChanged){busy=false;watcher.poke();await Promise.resolve();assert.equal(refreshes,1);}watcher.cancel();
  }
}));

test('A late retired read cannot erase the current connection read that mutation admission must drain',()=>clock(async c=>{
  let finishOld,finishNew,reads=0;const authority={collection:'collection',policy_revision:'7'};
  const watcher=new LibraryPolicyWatch({read:()=>new Promise(resolve=>{if(++reads===1)finishOld=resolve;else finishNew=resolve;}),current:()=>true,blocked:()=>false,revoked:()=>assert.fail('Unchanged authority revoked')});
  watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});const old=read(watcher);watcher.cancel();watcher.start({epoch:2,session:2,scope:{generation:'1',authority}});const current=read(watcher),reading=watcher.reading;
  finishOld({generation:'1',...authority});await old;assert.equal(watcher.reading,reading);
  let drained=false;const drain=watcher.drain().then(()=>{drained=true;});await Promise.resolve();assert.equal(drained,false);finishNew({generation:'1',...authority});await current;await drain;assert.equal(drained,true);assert.equal(c.queue.size,0);watcher.cancel();
}));

test('Push content changes defer behind a dirty editor while terminal authority retirement remains immediate',async()=>{
  for(const terminal of [false,true]){
    let hooks,dirty=true,changes=0,revoked=0,stops=0;
    const authority={collection:'collection',policy_revision:'7'},watcher=new LibraryPolicyWatch({read:async()=>({...authority,generation:'2'}),current:()=>true,blocked:()=>false,contentBlocked:()=>dirty,changed:()=>changes++,revoked:()=>revoked++,subscribe:value=>{hooks=value;return {stop:()=>stops++,poke(){},resume(){}};}});
    watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});await hooks.read();assert.equal(changes,0);assert.equal(revoked,0);
    if(terminal)hooks.closed();else{dirty=false;watcher.poke();await Promise.resolve();}
    assert.equal(changes,terminal?0:1);assert.equal(revoked,terminal?1:0);assert.equal(stops,1);watcher.cancel();
  }
});

test('Deferred visibility validation remains drained through foreground admission and terminal retirement',async()=>{
  let hooks,finish,revoked=0,changed=0;
  const authority={collection:'collection',policy_revision:'7'},validation=new Promise(resolve=>finish=resolve);
  const watcher=new LibraryPolicyWatch({read:async()=>({...authority,generation:'2'}),current:()=>true,blocked:()=>false,contentBlocked:()=>true,validateDeferred:()=>validation,changed:()=>changed++,revoked:()=>revoked++,subscribe:value=>{hooks=value;return {stop(){},poke(){},resume(){}};}});
  watcher.start({epoch:1,session:1,scope:{generation:'1',authority}});const observation=hooks.read();await Promise.resolve();await Promise.resolve();
  let drained=false;const drain=watcher.drain().then(()=>drained=true);await Promise.resolve();assert.equal(drained,false);
  hooks.closed();assert.equal(revoked,1);finish();await Promise.all([observation,drain]);assert.equal(changed,0);assert.equal(watcher.validation,null);
});
