import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryRecordSelectionReads} from '../../custom_components/vestahome/frontend/library-record-selection-reads.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {recordNode} from './record-test-dom.mjs';
import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
function fixture(){
  const library=recordNode('dialog');library.open=true;
  const list=recordNode();list.dataset.items='';library.append(list);
  const entries=Array.from({length:200},(_,index)=>({id:String(index),revision:'1',is_original:false}));
  const rows=entries.map(entry=>{const row=recordNode('button');row.dataset.item=entry.id;list.append(row);return row;});
  let gets=0,proofs=0,refreshes=0;
  const panel={library,pageEntries:entries,view:'deleted',epoch:1,librarySession:1,pageScope:{category_id:'category',generation:'1',authority:{collection:'collection',policy_revision:'1'}},workspace:{isConnected:true},client:{owned:true,busy:false,unresolved:false},buttons(){reader.sync();},
    async run(_dialog,action){reader.retire();this.working=true;try{await action(()=>{});}finally{this.working=false;}},async items(){refreshes++;},async refreshOwnedLibrary(){refreshes++;}};
  panel.client.page=async()=>{proofs++;return {generation:'1'};};
  panel.client.ownedPolicy=async()=>{proofs++;return {collection:'collection',policy_revision:'1',generation:'1'};};
  const reader=new LibraryRecordSelectionReads(panel,{trashed:value=>value.trashed,
    detail:async(_client,entry,check)=>{gets++;check();return {...entry,trashed:true,message:{}};}});
  return {panel,reader,entries,rows,counts:()=>({gets,proofs,refreshes})};
}
test('100 Deleted keyboard intents coalesce to one point read and one closing proof without locking rows',async()=>{
  const f=fixture();let work;
  for(let index=0;index<100;index++){work=f.reader.select(f.entries[index]);assert.notEqual(f.panel.working,true);}
  await work;assert.equal(f.panel.selected.id,'99');assert.equal(f.rows[99].focused,true);
  assert.deepEqual(f.counts(),{gets:1,proofs:1,refreshes:0});
});

test('Reselecting a Flagship row reuses its frame after policy proof and rereads a revised row',async()=>{
  const {reader,panel,entries,counts}=fixture(),binding={};
  panel.boardListRows=new Map([[entries[0].id,binding]]);
  await reader.select(entries[0]);
  const initial=panel.selected;
  await reader.select(entries[1]);
  await reader.select(entries[0]);
  assert.equal(panel.selected,initial);
  assert.deepEqual(counts(),{gets:2,proofs:3,refreshes:0});
  entries[0]={...entries[0],revision:'2'};
  await reader.select(entries[0]);
  assert.equal(panel.selected.revision,'2');
  assert.equal(binding.item,panel.selected);
  assert.deepEqual(counts(),{gets:3,proofs:4,refreshes:0});
});

test('Rechecking the selected Flagship row leaves its verified frame visible during a held policy read',async()=>{
  const {reader,panel,entries}=fixture(),row=entries[0];
  panel.boardListRows=new Map([[row.id,{}]]);
  await reader.select(row);
  const initial=panel.selected,held=deferred();
  panel.client.ownedPolicy=()=>held.promise;
  const pending=reader.select(row);
  assert.equal(panel.selected,initial);
  held.resolve({collection:'collection',policy_revision:'1',generation:'1'});
  await pending;
  assert.equal(panel.selected,initial);
});

for(const view of ['saved','deleted'])test(`${view}: first click survives busy background admission without another click`,async()=>{
  const f=fixture(),carrier=deferred();f.panel.view=view;f.panel.client.busy=true;
  f.reader.detail=async(_client,entry,check)=>{await carrier.promise;check();return {...entry,trashed:view==='deleted',message:{}};};
  const work=f.reader.select(f.entries[3]);
  assert.equal(f.rows[3].getAttribute('aria-pressed'),'true');assert.equal(f.rows[3].focused,true);
  assert.equal(f.panel.selected,null);assert.equal(f.panel.working,undefined);
  f.panel.client.busy=false;carrier.resolve();await work;
  assert.equal(f.panel.selected.id,'3');assert.equal(f.counts().proofs,1);
  assert.equal(f.panel.library.dataset.recordSelectionPending,undefined);
});

for(const replacement of ['category','view','session','epoch','client','generation','foreground','unresolved'])test(`Busy first-click intent cannot cross ${replacement} retirement`,async()=>{
  const f=fixture(),carrier=deferred();f.panel.client.busy=true;
  f.reader.detail=async(_client,entry,check)=>{await carrier.promise;check();return {...entry,trashed:true,message:{}};};
  const work=f.reader.select(f.entries[3]);await Promise.resolve();
  if(replacement==='category')f.panel.pageScope={...f.panel.pageScope,category_id:'other'};
  if(replacement==='view')f.panel.view='saved';
  if(replacement==='session')f.panel.librarySession++;
  if(replacement==='epoch')f.panel.epoch++;
  if(replacement==='client')f.panel.client={...f.panel.client};
  if(replacement==='generation')f.panel.client.generation=2;
  if(replacement==='foreground'){f.panel.working=true;f.reader.retire();}
  if(replacement==='unresolved')f.panel.client.unresolved=true;
  f.panel.client.busy=false;carrier.resolve();await work;
  assert.equal(f.panel.selected,null);assert.equal(f.counts().proofs,0);assert.equal(f.counts().refreshes,0);
});

test('Busy keyboard burst coalesces to the latest selection without moving scroll',async()=>{
  const f=fixture();f.panel.client.busy=true;f.panel.library.scrollTop=420;
  let work;for(let index=0;index<100;index++)work=f.reader.select(f.entries[index],{shiftKey:true});
  assert.equal(f.panel.deletedSelection.size,100);f.panel.client.busy=false;await work;
  assert.deepEqual(f.counts(),{gets:0,proofs:1,refreshes:0});assert.equal(f.panel.library.scrollTop,420);
});

for(const retire of [false,true])test(`Production read carrier queues the first click behind a background read (${retire?'retired':'admitted'})`,async()=>{
  const f=fixture(),carrier=deferred(),calls=[],client=new LibraryClient(new Set());
  client.connect({connection:{connected:true},async callWS(frame){
    const request=JSON.parse(frame.payload);calls.push(request.op);
    const value=request.op==='get_category'?await carrier.promise:request.op==='get'?{...f.entries[3],trashed:true,message:{}}:{collection:'collection',policy_revision:'1',generation:'1'};
    return {payload:JSON.stringify({version:2,result:value})};
  }});client.owned=true;f.panel.client=client;
  client.ownedPolicy=(_categories,check)=>client.readRequest({op:'policy'},check);
  f.reader.detail=(_client,entry,check)=>client.readRequest({op:'get',identity:entry.id},check);
  const background=client.readRequest({op:'get_category'});assert.equal(client.busy,true);
  const selection=f.reader.select(f.entries[3]);await Promise.resolve();
  assert.equal(f.rows[3].getAttribute('aria-pressed'),'true');assert.deepEqual(calls,['get_category']);
  if(retire){f.panel.pageScope={...f.panel.pageScope,category_id:'new-category'};f.reader.retire();}
  carrier.resolve({});await background;await selection;
  assert.deepEqual(calls,retire?['get_category']:['get_category','get','policy']);
  assert.equal(f.panel.selected?.id,retire?undefined:'3');assert.equal(client.busy,false);
});

test('A retained old row cannot enqueue selection into a newly admitted page with the same identity',async()=>{
  const f=fixture(),old=f.entries[3];f.panel.client.busy=true;
  f.panel.pageEntries=f.entries.map(entry=>({...entry,revision:'2'}));
  await f.reader.select(old);
  assert.equal(f.panel.deletedSelection,undefined);assert.equal(f.reader.previews.pending,undefined);
  assert.deepEqual(f.counts(),{gets:0,proofs:0,refreshes:0});
});
test('Shift range remains painted while an obsolete point read fails; ranges need no point payloads',async()=>{
  const f=fixture(),pending=deferred();f.reader.detail=()=>pending.promise;
  const first=f.reader.select(f.entries[0]);await Promise.resolve();
  f.reader.select(f.entries[1],{shiftKey:true});f.reader.select(f.entries[2],{shiftKey:true});
  assert.deepEqual([...f.panel.deletedSelection],['0','1','2']);assert.equal(f.rows[0].getAttribute('aria-pressed'),'true');
  pending.reject(Object.assign(Error('obsolete'),{code:'stale_revision'}));await first;
  assert.equal(f.panel.selected,null);assert.equal(f.counts().refreshes,0);assert.equal(f.counts().proofs,1);
});
test('Foreground retirement and category replacement discard late preview without a closing read or repaint',async()=>{
  for(const foreground of [true,false]){
    const f=fixture(),pending=deferred();f.reader.detail=()=>pending.promise;
    const work=f.reader.select(f.entries[0]);await Promise.resolve();
    if(foreground){f.panel.working=true;f.reader.retire();}else f.panel.pageScope={...f.panel.pageScope};
    pending.resolve({...f.entries[0],trashed:true,message:{}});await work;
    assert.equal(f.panel.selected,null);assert.equal(f.counts().proofs,0);assert.equal(f.counts().refreshes,0);
  }
});
test('Changed generation makes one scoped refresh request',async()=>{
  const f=fixture();f.panel.client.ownedPolicy=async()=>({collection:'collection',policy_revision:'1',generation:'2'});
  await f.reader.select(f.entries[0]);assert.equal(f.counts().refreshes,1);assert.equal(f.panel.selected,null);
});

test('A Board-only interval rechecks cached selection with a point read and keeps the current view',async()=>{
  const f=fixture(),row=f.entries[0];
  f.panel.boardListRows=new Map([[row.id,{}]]);
  await f.reader.select(row);
  f.panel.client.ownedPolicy=async()=>({collection:'collection',policy_revision:'1',generation:'74',move_floors:{boards:'1'}});
  await f.reader.select(row);
  assert.equal(f.panel.selected.id,row.id);
  assert.equal(f.counts().gets,2);
  assert.equal(f.counts().refreshes,0);
});

test('A Rotation-only interval retains the exact selected Board frame without another payload',async()=>{
  const f=fixture(),row=f.entries[0];
  f.panel.boardListRows=new Map([[row.id,{}]]);
  await f.reader.select(row);
  const original=f.panel.selected;
  f.panel.client.ownedPolicy=async()=>({collection:'collection',policy_revision:'1',generation:'74',move_floors:{note_rotations:'1'}});
  await f.reader.select(row);
  assert.equal(f.panel.selected,original);
  assert.equal(f.counts().gets,1);
  assert.equal(f.counts().refreshes,0);
});

test('Projected action permissions exclude ineligible range members without blocking a single preview',async()=>{
  const f=fixture();Object.assign(f.entries[0],{can_restore:false,can_purge:false});
  await f.reader.select(f.entries[0]);assert.equal(f.panel.selected.id,'0');
  await f.reader.select(f.entries[2],{shiftKey:true});assert.deepEqual([...f.panel.deletedSelection],['1','2']);
});

test('Production keyboard routing extends Saved and Deleted ranges without waiting for selection reads',async()=>{
  for(const view of ['saved','deleted']){
    const f=fixture();f.panel.view=view;
    f.panel.getListKeyboard=LibraryPanel.prototype.getListKeyboard;
    const list=recordNode('div');list.dataset.items='';f.panel.library.replaceChildren(list);list.append(...f.rows);
    let focused=f.rows[0];
    for(const row of f.rows)row.focus=()=>{focused=row;};
    f.panel.selectLibraryItem=(entry,_row,event)=>f.reader.select(entry,event);
    f.panel.selectDeletedItem=(entry,event)=>f.reader.select(entry,event);
    f.panel[view==='saved'?'savedAnchor':'deletedAnchor']='0';
    for(let index=1;index<=100;index++){
      let prevented=false;
      LibraryPanel.prototype.handleListKey.call(f.panel,{target:focused,key:'ArrowDown',shiftKey:true,preventDefault(){prevented=true;},stopPropagation(){}});
      assert.equal(prevented,true);assert.equal(focused,f.rows[index]);
      assert.equal(f.panel[view==='saved'?'savedSelection':'deletedSelection'].size,index+1);
      assert.notEqual(f.panel.working,true);
    }
    await f.reader.task;
    assert.deepEqual(f.counts(),{gets:0,proofs:1,refreshes:0});
  }
});

test('Stale selected preview refreshes its current window and fills the revised row without refocusing',async()=>{
  const f=fixture(),{panel,reader,entries}=f;
  const previous=panel.pageScope;
  let scoped=0;
  panel.refreshOwnedLibrary=async({scope})=>{
    assert.equal(scope,previous);
    ++scoped;
    panel.pageScope={...scope,generation:'2'};
    panel.pageEntries=[{...entries[3],revision:'2'}];
    panel.client.ownedPolicy=async()=>({...scope.authority,generation:'2'});
  };
  reader.detail=async(_client,row)=>({...row,revision:'2',trashed:true,message:{}});
  await reader.select(entries[3]);
  assert.equal(scoped,1);
  assert.deepEqual([...panel.deletedSelection],['3']);
  assert.equal(panel.selected.revision,'2');
  assert.equal(f.counts().refreshes,0);
});

test('Navigation during stale preview recovery cannot start a replacement preview',async()=>{
  const f=fixture(),recovery=deferred(),started=deferred();
  f.panel.refreshOwnedLibrary=()=>{started.resolve();return recovery.promise;};
  f.reader.detail=async(_client,row)=>({...row,revision:'2',trashed:true,message:{}});
  const selecting=f.reader.select(f.entries[3]);
  await started.promise;
  f.panel.view='saved';
  f.panel.pageScope={...f.panel.pageScope,generation:'2'};
  recovery.resolve();
  await selecting;
  assert.equal(f.panel.selected,null);
  assert.equal(f.panel.library.dataset.recordSelectionPending,undefined);
});

test('A selected unaffected Board can finish its preview during a local move',async()=>{
  const f=fixture(),{panel,reader,entries}=f;
  const held=deferred(),started=deferred();
  Object.assign(panel,{working:true,canNavigateRecordsDuringSavedMove:true,savedMoveBrowsing:{},
    visibleBoardMoveEntries:()=>panel.pageEntries.filter(row=>row.id!=='0')});
  entries[3].can_restore=true;
  reader.detail=async()=>{started.resolve();return held.promise;};
  assert.equal(reader.selectDuringMove(entries[0]),false);
  assert.equal(reader.selectDuringMove(entries[3]),true);
  await started.promise;
  panel.pageScope={...panel.pageScope,generation:'74'};
  panel.client.ownedPolicy=async()=>({...panel.pageScope.authority,generation:'74',move_floors:{boards:'1'}});
  held.resolve({...entries[3],trashed:true,message:{}});
  await reader.sync();
  assert.equal(panel.selected.id,'3');
  assert.equal(panel.working,true);
  assert.equal(f.counts().refreshes,0);
});
