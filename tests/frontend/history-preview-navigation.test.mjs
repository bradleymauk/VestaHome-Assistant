import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {historyRenderFixture} from './history-render-fixture.mjs';
import {RotationHistory} from '../../custom_components/vestahome/frontend/rotation-history.js';

const flush=async()=>{for(let i=0;i<12;i++)await Promise.resolve();};

test('History Delete works from a row action while modified/repeated Delete remains inert',()=>withRecordDom(document=>{
  const f=historyRenderFixture(document,2),row=f.host.children[0],action=recordNode('button');row.append(action);let asks=0;
  f.panel.ask=kind=>{assert.equal(kind,'delete');asks++;};
  const event=extra=>({target:action,currentTarget:row,key:'Delete',preventDefault(){this.defaultPrevented=true;},stopPropagation(){},...extra});
  row.onkeydown(event());assert.equal(asks,1);
  row.onkeydown(event({repeat:true}));row.onkeydown(event({ctrlKey:true}));assert.equal(asks,1);f.cleanup();
}));
function key(f,index,name,extra={}){
  const choice=f.host.children[index].querySelector('[data-history-select]');
  const event={target:choice,currentTarget:choice,key:name,preventDefault(){this.prevented=true;},...extra};choice.onkeydown(event);return event;
}
test('History Shift+Arrow selection updates during a held board preview without foreground work admission',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,4),get=f.panel.client.get;let release;
  f.panel.client.get=async(...args)=>{await new Promise(resolve=>release=resolve);return get(...args);};
  const preview=f.panel.select(f.page.entries[0]);await flush();
  try{key(f,0,'ArrowDown',{shiftKey:true});assert.deepEqual([...f.panel.selection],f.page.entries.slice(0,2).map(row=>row.id));assert.equal(f.panel.working,false);assert.equal(f.panel.preview,null);}
  finally{release();await preview;f.cleanup();}
}));

test('Latest single History selection coalesces intermediate board previews and paints only the final record',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,5),get=f.panel.client.get,calls=[];let active=0,maximum=0;
  f.panel.client.get=(scope,entry)=>{active++;maximum=Math.max(maximum,active);return new Promise((resolve,reject)=>calls.push({entry,resolve:async()=>{active--;resolve(await get(scope,entry));},reject:()=>{active--;reject(Error('Retired read'));}}));};
  try{
    const pending=f.panel.select(f.page.entries[0]);await flush();const paints=f.stats().paints;
    key(f,0,'ArrowDown');key(f,1,'ArrowDown',{repeat:true});key(f,2,'End');assert.equal(f.panel.selected.id,f.page.entries[4].id);assert.equal(f.panel.preview,null);assert.equal(calls.length,1);
    calls[0].reject();await flush();assert.equal(calls.length,2);assert.equal(calls[1].entry.id,f.page.entries[4].id);assert.equal(f.panel.scope,f.page);assert.equal(f.panel.q('[data-notice]').textContent,'');
    await calls[1].resolve();await pending;assert.equal(maximum,1);assert.equal(f.panel.preview.record.id,f.page.entries[4].id);assert.equal(f.stats().paints,paints+1);assert.equal(f.panel.previewRead,null);assert.equal(f.panel.working,false);
  }finally{f.cleanup();}
}));

test('Held arrows and Shift Home/End ranges, Ctrl focus, Ctrl+A/Space and repeated keys stay local during preview',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,6),get=f.panel.client.get;let release;f.panel.client.get=async(...args)=>{await new Promise(resolve=>release=resolve);return get(...args);};
  const pending=f.panel.select(f.page.entries[0]);await flush();try{
    for(let i=0;i<4;i++)key(f,i,'ArrowDown',{shiftKey:true,repeat:i>0});assert.equal(f.panel.selection.size,5);assert.equal(f.root.activeElement,f.host.children[4].querySelector('[data-history-select]'));
    key(f,4,'Home',{shiftKey:true});assert.deepEqual([...f.panel.selection],[f.page.entries[0].id]);key(f,0,'End',{shiftKey:true});assert.equal(f.panel.selection.size,6);
    const selected=f.panel.selection;key(f,5,'Home',{ctrlKey:true});assert.equal(f.panel.selection,selected);assert.equal(f.panel.preview,null);
    key(f,0,' ',{ctrlKey:true});assert.equal(f.panel.selection.size,5);key(f,0,' ',{ctrlKey:true,repeat:true});assert.equal(f.panel.selection.size,5);
    key(f,0,'a',{ctrlKey:true});assert.equal(f.panel.selection.size,6);let confirmations=0;f.panel.ask=()=>confirmations++;key(f,0,'Delete',{repeat:true});assert.equal(confirmations,0);
    release();await pending;assert.equal(f.panel.preview,null);assert.equal(f.reads.length,1);assert.equal(f.panel.q('[data-notice]').textContent,'');
  }finally{f.cleanup();}
}));

test('Shift starts a range from the focused History row before any pointer selection',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,4);try{key(f,0,'ArrowDown',{shiftKey:true});assert.deepEqual([...f.panel.selection],f.page.entries.slice(0,2).map(row=>row.id));assert.equal(f.reads.length,0);}finally{f.cleanup();}
}));

for(const mode of ['closed','generation','connection','connection-closed','scope','disconnected','pending'])test('Retired History preview is quiet after '+mode,()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,3);let release;const scope=f.panel.scope,pendingOriginal={original:true};f.panel.client.get=()=>new Promise(resolve=>release=resolve);
  const pending=f.panel.select(scope.entries[0]);await flush();const paints=f.stats().paints;
  try{
    if(mode==='closed'){f.panel.epoch++;f.panel.dialog.open=false;f.panel.clear();}else if(mode==='generation')f.panel.client.generation++;else if(mode==='connection')f.panel.workspace._hass={connection:{}};else if(mode==='connection-closed')f.panel.workspace._hass.connection.connected=false;else if(mode==='scope')f.panel.scope={...scope};else if(mode==='disconnected')f.panel.workspace.isConnected=false;else f.panel.client.pending=pendingOriginal;
    release({...scope.entries[0],message:{bits:Array.from({length:6},()=>Array(22).fill('A'))}});await pending;assert.equal(f.panel.preview,null);assert.equal(f.stats().paints,paints);assert.equal(f.panel.q('[data-notice]').textContent,'');if(mode==='pending')assert.equal(f.panel.client.pending,pendingOriginal);
  }finally{f.cleanup();}
}));

test('Current History preview failures still invalidate authority and preserve original recovery',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,3);f.panel.client.get=async()=>{throw Object.assign(Error('Denied'),{code:'connected_unauthorized'});};
  try{await f.panel.select(f.page.entries[0]);assert.equal(f.panel.scope,null);assert.equal(f.panel.selection.size,0);assert.match(f.panel.q('[data-notice]').textContent,/History unavailable/);assert.equal(f.root.activeElement,f.panel.q('[data-refresh]'));assert.equal(f.writes.length,0);}finally{f.cleanup();}
}));

test('Foreground History work retires and drains previews before admission and still blocks navigation',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,4),get=f.panel.client.get;let release,admitted=0;f.panel.client.get=async(...args)=>{await new Promise(resolve=>release=resolve);return get(...args);};
  const preview=f.panel.select(f.page.entries[0]);await flush();key(f,0,'ArrowDown');const selected=f.panel.selection;
  const foreground=f.panel.run(async valid=>{valid();admitted++;});assert.equal(f.panel.working,true);key(f,1,'ArrowDown',{shiftKey:true});assert.equal(f.panel.selection,selected);assert.equal(admitted,0);
  release();await Promise.all([preview,foreground]);assert.equal(admitted,1);assert.equal(f.reads.length,1);assert.equal(f.panel.preview,null);assert.equal(f.panel.working,false);f.cleanup();
}));

test('History preview gestures respect nested input, IME and pending-original boundaries',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,3),selection=f.panel.selection;try{
    for(const extra of [{isComposing:true},{altKey:true},{target:{}},{defaultPrevented:true}])key(f,0,'ArrowDown',extra);assert.equal(f.panel.selection,selection);assert.equal(f.reads.length,0);
    const original=f.panel.client.pending={original:true};await f.panel.select(f.page.entries[1]);assert.equal(f.panel.selection.size,1);assert.equal(f.reads.length,0);assert.equal(f.panel.client.pending,original);assert.equal(f.panel.preview,null);
  }finally{f.cleanup();}
}));

for(const mode of ['first-page','closing-policy'])test('Retired rotation History '+mode+' cannot paint after newer board selection',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,3),row=f.page.entries[0];Object.assign(row,{kind:'rotation',revision:'3'});const reader=f.panel.rotationHistory=new RotationHistory(f.panel),calls=[];let release,policies=0;
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))},entry={id:f.page.store_id,board:f.page.collection,message,transition:null};
  reader.request=async request=>{
    calls.push(request.op);if(request.op==='policy'){policies++;if(mode==='closing-policy'&&policies===2)await new Promise(resolve=>release=resolve);return {collection:f.page.collection,policy_revision:'1'};}
    if(mode==='first-page')await new Promise(resolve=>release=resolve);
    return {record:{id:row.identity,revision:row.revision,name:'Retained run'},definition:{version:1,frequency_minutes:5,duration_minutes:10,entries:[entry]},cursor:0,next_cursor:null,total:1,slots:[{slot:0,at_utc:'2026-11-20T12:00:00Z'}]};
  };
  try{const pending=f.panel.select(row);await flush();assert.equal(typeof release,'function');key(f,0,'ArrowDown');release();await pending;assert.equal(f.panel.preview.record.id,f.page.entries[1].id);assert.equal(f.panel.selected.id,f.page.entries[1].id);assert.equal(f.panel.q('[data-preview]').className.includes('rotation-history-preview'),false);assert.equal(f.panel.q('[data-notice]').textContent,'');if(mode==='first-page')assert.equal(policies,1);assert.equal(f.writes.length,0);}finally{f.cleanup();}
}));

test('A rotation entry in an unsupported History scope cannot enter the preview adapter',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,2);delete f.panel.scope.snapshot;f.page.entries[0].kind='rotation';f.panel.rotationHistory={show(){assert.fail('Native scope entered rotation reader');}};
  try{await f.panel.select(f.page.entries[0]);assert.equal(f.panel.scope,null);assert.match(f.panel.q('[data-notice]').textContent,/History unavailable/);}finally{f.cleanup();}
}));

test('Closing and reopening History coalesces the new preview without letting the old failure clear it',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,3),get=f.panel.client.get,calls=[];f.panel.client.get=(scope,entry)=>new Promise((resolve,reject)=>calls.push({entry,resolve:async()=>resolve(await get(scope,entry)),reject}));
  try{
    const old=f.panel.select(f.page.entries[0]);await flush();f.panel.dialog.open=false;f.panel.epoch++;f.panel.clear();f.panel.dialog.open=true;f.panel.client.generation++;f.adopt();
    const current=f.panel.scope,latest=f.panel.select(current.entries[2]);assert.equal(calls.length,1);calls[0].reject(Error('Closed old connection'));await flush();assert.equal(calls.length,2);assert.equal(calls[1].entry,current.entries[2]);await calls[1].resolve();await Promise.all([old,latest]);
    assert.equal(f.panel.scope,current);assert.equal(f.panel.preview.record.id,current.entries[2].id);assert.equal(f.panel.q('[data-notice]').textContent,'');
  }finally{f.cleanup();}
}));

test('Authorized rotation History renders only its current selection and disposes its carousel on clearing',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,2),row=f.page.entries[0];Object.assign(row,{kind:'rotation',revision:'3'});f.panel.workspace.capabilities={display:f.panel.metadata.display};
  const reader=f.panel.rotationHistory=new RotationHistory(f.panel),message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
  reader.request=async request=>request.op==='policy'?{collection:f.page.collection,policy_revision:'1'}:{record:{id:row.identity,revision:row.revision,name:'Run'},definition:{version:1,frequency_minutes:5,duration_minutes:10,entries:[{id:f.page.store_id,board:f.page.collection,message,transition:null}]},cursor:0,next_cursor:null,total:1,slots:[{slot:0,at_utc:'2026-11-20T12:00:00Z'}]};
  try{await f.panel.select(row);assert.equal(f.panel.selected,row);assert.equal(f.panel.q('[data-detail]').hidden,false);assert.equal(f.panel.q('[data-notice]').textContent,'');const carousel=f.panel.historyCarousel;assert.ok(carousel);f.panel.clear();assert.equal(carousel.disposed,true);assert.equal(f.panel.historyCarousel,null);assert.equal(f.panel.q('[data-detail]').hidden,true);}finally{f.cleanup();}
}));

test('Opening then cancelling a confirmation cannot revive an abandoned History preview',()=>withRecordDom(async document=>{
  const f=historyRenderFixture(document,3),nodes=new Map();let release;f.panel.client.get=()=>new Promise(resolve=>release=resolve);
  f.panel.rotationHistory=new RotationHistory(f.panel);
  f.panel.confirm=recordNode('dialog');f.panel.confirm.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,document.createElement('button'));return nodes.get(selector);};
  try{const preview=f.panel.select(f.page.entries[0]);await flush();f.panel.ask('delete',f.page.entries[0]);assert.equal(f.panel.confirm.open,true);f.panel.confirm.close();release({...f.page.entries[0],message:{bits:Array.from({length:6},()=>Array(22).fill('A'))}});await preview;assert.equal(f.panel.preview,null);assert.equal(f.panel.q('[data-detail]').hidden,true);assert.equal(f.panel.scope,f.page);assert.equal(f.panel.q('[data-notice]').textContent,'');assert.equal(f.writes.length,0);}finally{f.cleanup();}
}));
