import test from 'node:test';
import assert from 'node:assert/strict';
import {ContinuousBoardList} from '../custom_components/vestahome/frontend/library-continuous-boards.js';

function fixture(view='saved'){
  const row=index=>({id:String(index),revision:1,...(view==='saved'?{trashed:false}:{}),category_id:'category'}),calls=[],selected=[];
  const api={enabled:true,blocked:false,epoch:1,session:1,view,scope:{generation:'4',authority:{collection:'collection',policy_revision:'2'},category_id:'category',trashed:view==='deleted'},entries:Array.from({length:32},(_,i)=>row(i)),next:{page:1},host:{clientHeight:400,scrollHeight:1000,scrollTop:0},invalidated:0,
    async run(action){this.blocked=true;try{return await action(()=>{});}finally{this.blocked=false;}},
    async policy(){calls.push('policy');return {generation:'4',collection:'collection',policy_revision:'2'};},
    async page(options){calls.push(options);return {generation:'4',entries:Array.from({length:32},(_,i)=>row(options.cursor.page*32+i)),next_cursor:options.cursor.page<2?{page:options.cursor.page+1}:null};},
    commit(entries,next){this.entries=entries;this.next=next;},async draw(){calls.push('draw');},restoreFocus(){},invalidate(){this.invalidated++;},select(entry,modifiers){selected.push({entry,modifiers});}};
  return {api,calls,selected,loader:new ContinuousBoardList(api)};
}

for(const view of ['saved','deleted'])test(view+' scroll appends bounded metadata and preserves the preceding rows',async()=>{
  const {api,calls,loader}=fixture(view),first=api.entries[0];await loader.observe();assert.equal(calls.length,0);
  api.host.scrollTop=600;await loader.observe();assert.equal(api.entries.length,64);assert.equal(api.entries[0],first);
  assert.equal(calls.filter(value=>value==='policy').length,2);assert.equal(calls.find(value=>value.limit).limit,32);
  assert.equal(calls.find(value=>value.limit).include_details,true);assert.equal(api.invalidated,0);
});

test('Shift boundary navigation appends before continuing the same range; End reaches the retained final row',async()=>{
  const {api,selected,loader}=fixture(),modifiers={shiftKey:true,selectionAnchor:'30'};
  await loader.load({selectionOffset:0,modifiers});assert.equal(selected[0].entry.id,'32');assert.equal(selected[0].modifiers,modifiers);
  await loader.end();assert.equal(api.entries.length,96);assert.equal(selected.at(-1).entry.id,'95');assert.equal(api.entries[0].id,'0');
});

test('Fresh proof, cursor progress, lifecycle, duplicates and retired sessions fence every append',async()=>{
  for(const mode of ['generation','authority','duplicate','cursor','lifecycle','session']){
    const {api,loader}=fixture(),read=api.page.bind(api);api.page=async options=>{const page=await read(options);if(mode==='generation')page.generation='5';if(mode==='authority')api.policy=async()=>({generation:'4',collection:'other',policy_revision:'2'});if(mode==='duplicate')page.entries[0].id='0';if(mode==='cursor')page.next_cursor=api.next;if(mode==='lifecycle')page.entries[0].trashed=true;if(mode==='session')api.session++;return page;};
    await assert.rejects(loader.load());assert.equal(api.entries.length,32,mode);assert.equal(api.invalidated,mode==='session'?0:1,mode);
  }
});

test('Concurrent scroll events share one admission and busy, unresolved or retired lists do not dispatch',async()=>{
  const {api,calls,loader}=fixture();let release;const wait=new Promise(resolve=>release=resolve),policy=api.policy.bind(api);api.policy=async()=>{await wait;return policy();};
  const first=loader.load();assert.equal(loader.load(),undefined);release();await first;assert.equal(calls.filter(value=>value.limit).length,1);
  api.enabled=false;assert.equal(loader.load(),undefined);api.enabled=true;api.blocked=true;assert.equal(loader.load(),undefined);
});
