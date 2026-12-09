import test from 'node:test';
import assert from 'node:assert/strict';
import {ContinuousBoardList} from '../../custom_components/vestahome/frontend/library-continuous-boards.js';
import {readLibraryBoardWindow} from '../../custom_components/vestahome/frontend/library-client.js';
import {projectPeerBoardMove} from '../../custom_components/vestahome/frontend/library-move-projection.js';

function fixture(view='saved',product=null){
  const row=index=>({id:String(index),revision:1,...(view==='saved'?{trashed:false}:{}),category_id:'category'}),calls=[],selected=[];
  const api={enabled:true,blocked:false,epoch:1,session:1,view,scope:{generation:'4',authority:{collection:'collection',policy_revision:'2'},category_id:'category',trashed:view==='deleted'},entries:Array.from({length:32},(_,i)=>row(i)),next:{page:1},host:{clientHeight:400,scrollHeight:1000,scrollTop:0},failures:[],refreshes:[],
    client:{product,
      async ownedPolicy(){calls.push('policy');return {generation:'4',collection:'collection',policy_revision:'2'};},
      async page(_op,options){calls.push(options);return {product,generation:'4',policy_revision:'2',entries:Array.from({length:32},(_,i)=>row(options.cursor.page*32+i)),next_cursor:options.cursor.page<2?{page:options.cursor.page+1}:null};}},
    commit(entries,next){this.entries=entries;this.next=next;},async draw(){calls.push('draw');},restoreFocus(){},
    async restoreWindow(scope,check){check();this.refreshes.push(scope.category_id);},
    reportFailure(error){this.failures.push(error.code);},select(entry,modifiers){selected.push({entry,modifiers});}};
  return {api,calls,selected,loader:new ContinuousBoardList(api)};
}

for(const product of [null,'Note'])for(const view of ['saved','deleted'])test((product??'Flagship')+' '+view+' scroll appends bounded metadata and preserves the preceding rows',async()=>{
  const {api,calls,loader}=fixture(view,product),first=api.entries[0];await loader.observe();assert.equal(calls.length,0);
  api.host.scrollTop=600;await loader.observe();assert.equal(api.entries.length,64);assert.equal(api.entries[0],first);
  assert.equal(calls.filter(value=>value==='policy').length,2);assert.equal(calls.find(value=>value.limit).limit,32);
  assert.equal(calls.find(value=>value.limit).include_details,true);assert.deepEqual(api.failures,[]);
});

test('Shift boundary navigation appends before continuing the same range; End reaches the retained final row',async()=>{
  const {api,selected,loader}=fixture(),modifiers={shiftKey:true,selectionAnchor:'30'};
  await loader.load({selectionOffset:0,modifiers});assert.equal(selected[0].entry.id,'32');assert.equal(selected[0].modifiers,modifiers);
  await loader.end();assert.equal(api.entries.length,96);assert.equal(selected.at(-1).entry.id,'95');assert.equal(api.entries[0].id,'0');
});

for(const product of [null,'Note'])test((product??'Flagship')+' append keeps a newer keyboard selection',async()=>{
  const {api,selected,loader}=fixture('saved',product);
  const entered=Promise.withResolvers(),release=Promise.withResolvers(),read=api.client.page.bind(api.client);
  api.selection=new Set(['31']);
  api.client.page=async(...args)=>{entered.resolve();await release.promise;return read(...args);};
  const pending=loader.load({selectionOffset:0,modifiers:{shiftKey:true,selectionAnchor:'31'}});
  await entered.promise;
  assert.equal(api.blocked,false);
  assert.equal(loader.load(),undefined);
  api.selection=new Set(['30']);
  release.resolve();
  await pending;
  assert.equal(api.entries.length,64);
  assert.deepEqual([...api.selection],['30']);
  assert.deepEqual(selected,[]);
});

for(const product of [null,'Note'])test((product??'Flagship')+' resumes the keyboard range only in the rebuilt Board window',async()=>{
  for(const mode of ['append','already loaded','retired focus','retired authority','retired anchor','stale again','focus during retry']){
    const {api,selected,loader}=fixture('saved',product),modifiers={shiftKey:true,selectionAnchor:'30'};
    let reads=0,rebuilds=0;
    api.focused={};
    const read=api.client.page.bind(api.client);
    api.client.ownedPolicy=async()=>({...api.scope.authority,generation:api.scope.generation});
    api.client.page=async(op,options)=>{
      const page=await read(op,options);
      reads++;
      if(reads===2&&mode==='focus during retry')api.focused={};
      page.generation=reads===1||mode==='stale again'?'9':'5';
      return page;
    };
    api.restoreWindow=async(scope,check)=>{
      check();rebuilds++;
      api.scope={...scope,generation:'5',authority:{...scope.authority,
        policy_revision:mode==='retired authority'?'3':scope.authority.policy_revision}};
      api.epoch++;
      if(mode==='already loaded')api.entries=[...api.entries,{...api.entries.at(-1),id:'32'}];
      if(mode==='retired focus')api.focused={};
      if(mode==='retired anchor')api.entries=api.entries.filter(entry=>entry.id!=='30');
    };
    await loader.load({selectionOffset:0,modifiers});
    const resumes=mode==='append'||mode==='already loaded';
    assert.deepEqual(selected.map(({entry})=>entry.id),resumes?['32']:[],mode);
    if(resumes)assert.equal(selected[0].modifiers,modifiers,mode);
    assert.equal(reads,['append','stale again','focus during retry'].includes(mode)?2:1,mode);
    assert.equal(rebuilds,mode==='stale again'?2:1,mode);
  }
});

test('Fresh proof, cursor progress, lifecycle, duplicates and retired sessions fence every append',async()=>{
  for(const product of [null,'Note'])for(const mode of ['generation','authority','duplicate','cursor','lifecycle','session','client','unavailable']){
    const {api,loader}=fixture('saved',product),read=api.client.page.bind(api.client);
    api.client.page=async(op,options)=>{
      const page=await read(op,options);
      if(mode==='generation')page.generation='5';
      if(mode==='authority')api.client.ownedPolicy=async()=>({generation:'4',collection:'other',policy_revision:'2'});
      if(mode==='duplicate')page.entries[0].id='0';
      if(mode==='cursor')page.next_cursor=api.next;
      if(mode==='lifecycle')page.entries[0].trashed=true;
      if(mode==='session')api.session++;
      if(mode==='client')api.client={...api.client};
      if(mode==='unavailable')throw Object.assign(Error(),{code:'library_unavailable'});
      return page;
    };
    await loader.load();
    assert.equal(api.entries.length,32,mode);
    assert.deepEqual(api.refreshes,['authority','session','client','unavailable'].includes(mode)?[]:['category'],mode);
    assert.deepEqual(api.failures,mode==='authority'?['connected_unauthorized']:mode==='unavailable'?['library_unavailable']:[],mode);
  }
});

test('Concurrent scroll events share one admission and busy, unresolved or retired lists do not dispatch',async()=>{
  const {api,calls,loader}=fixture();let release;const wait=new Promise(resolve=>release=resolve),policy=api.client.ownedPolicy.bind(api.client);api.client.ownedPolicy=async()=>{await wait;return policy();};
  const first=loader.load();assert.equal(loader.load(),undefined);release();await first;assert.equal(calls.filter(value=>value.limit).length,1);
  api.enabled=false;assert.equal(loader.load(),undefined);api.enabled=true;api.blocked=true;assert.equal(loader.load(),undefined);
});

test('A keyboard request joins a pending scroll append and advances the original range once',async()=>{
  const {api,calls,selected,loader}=fixture(),release=Promise.withResolvers(),modifiers={shiftKey:true,selectionAnchor:'0'};
  const read=api.client.page.bind(api.client);
  api.client.page=async(...args)=>{await release.promise;return read(...args);};
  api.host.scrollTop=600;
  const scroll=loader.observe();
  const keyboard=loader.load({selectionOffset:0,modifiers});
  release.resolve();
  await Promise.all([scroll,keyboard]);
  assert.equal(calls.filter(value=>value.limit).length,1);
  assert.equal(selected.length,1);
  assert.equal(selected[0].entry.id,'32');
  assert.equal(selected[0].modifiers,modifiers);
});

for(const product of [null,'Note'])test((product??'Flagship')+' resumes a blocked scroll once within the same view',async()=>{
  for(const retire of [null,'scroll','category','session']){
    const {api,calls,loader}=fixture('saved',product);
    api.blocked=true;api.host.scrollTop=600;
    await loader.observe();
    assert.equal(calls.length,0);
    if(retire==='scroll')api.host.scrollTop=0;
    if(retire==='category')api.scope={...api.scope,category_id:'another-category'};
    if(retire==='session')api.session++;
    api.blocked=false;
    await Promise.all([loader.resume(),loader.resume()]);
    assert.equal(calls.filter(value=>value.limit).length,retire?0:1);
    assert.equal(api.entries.length,retire?32:64);
  }
});

test('Compact and expanded Board move rows apply membership to the same verified record',()=>{
  const previous={id:'board',name:'Board',revision:'2',category_id:'source',can_edit:true};
  const move={id:'board',revision:'3',category_id:'destination'};
  const expected={...previous,...move};
  assert.deepEqual(projectPeerBoardMove(previous,move),expected);
  assert.deepEqual(projectPeerBoardMove(previous,{...move,name:'Board',is_original:false,can_edit:false}),expected);
  assert.equal(projectPeerBoardMove(previous,{...move,name:'Renamed'}),null);
  assert.equal(projectPeerBoardMove(previous,{...move,revision:'2'}),null);
  assert.equal(projectPeerBoardMove(previous,{...move,id:'other'}),null);
});

test('An empty terminal page exhausts the cursor when rebuilding a Board window',async()=>{
  const row={id:'board',category_id:'category',trashed:false};
  const client={page:async(_op,{cursor})=>({generation:'4',entries:cursor?[]:[row],
    next_cursor:cursor?null:{offset:1}})};
  const page=await readLibraryBoardWindow(client,{limit:32,category_id:'category',trashed:false},()=>{},
    {generation:'4',collection:'collection',policy_revision:'2'},2);
  assert.deepEqual(page.entries,[row]);
  assert.equal(page.next_cursor,null);
});

for(const product of ['Note','Flagship'])test(product+' rebuilds a 73-row window through the same cursor and identity admission',async()=>{
  const rows=Array.from({length:73},(_,id)=>({id:String(id),category_id:'category',trashed:false}));
  const policy={generation:'4',collection:'collection',policy_revision:'2'};
  const client={product:product==='Note'?product:undefined,async page(_op,{cursor}){
    const offset=cursor?.offset??0;
    return {product,generation:'4',policy_revision:'2',entries:rows.slice(offset,offset+32),
      next_cursor:offset+32<rows.length?{offset:offset+32}:null};
  }};
  const read=client.page.bind(client);
  const window=()=>readLibraryBoardWindow(client,{limit:32,category_id:'category',trashed:false},()=>{},policy,73);
  assert.deepEqual((await window()).entries,rows);
  for(const fault of ['duplicate-first','empty-first','repeat-cursor','cycled-final-cursor','wrong-category','wrong-lifecycle']){
    client.page=async(op,args)=>{
      const page=await read(op,args);
      if(!args.cursor&&fault==='duplicate-first')page.entries[1]=page.entries[0];
      if(!args.cursor&&fault==='empty-first')page.entries=[];
      if(args.cursor&&fault==='repeat-cursor')page.next_cursor=args.cursor;
      if(args.cursor?.offset===64&&fault==='cycled-final-cursor')page.next_cursor={offset:32};
      if(!args.cursor&&fault==='wrong-category')page.entries[0]={...page.entries[0],category_id:'other'};
      if(args.cursor&&fault==='wrong-lifecycle')page.entries[0]={...page.entries[0],trashed:true};
      return page;
    };
    await assert.rejects(window(),{code:'stale_page'});
  }
});
