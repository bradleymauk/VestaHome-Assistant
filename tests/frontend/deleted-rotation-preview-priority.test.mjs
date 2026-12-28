import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {deletedFixture,deletedFlush} from './deleted-rotation-fixture.mjs';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryBulkDiagnostic} from '../../custom_components/vestahome/frontend/library-bulk-diagnostic.js';

const deferred=()=>{let resolve;const promise=new Promise(yes=>resolve=yes);return {promise,resolve};};

for(const saved of [false,true])test(`${saved?'Saved':'Deleted'} rotation viewport preview window covers every visible compact row`,()=>fixture(async({view})=>{
  view.list.getBoundingClientRect=()=>({top:3601,bottom:4201,height:600});
  for(const [index,entry]of view.filtered().entries())view.rows.get(entry.id).row.getBoundingClientRect=()=>({top:index*90,bottom:(index+1)*90,height:90});
  view.scroll();await deletedFlush();await view.windowTask;
  for(const entry of view.filtered().slice(40,47))assert.ok(view.payloads.has(entry.id),'Visible rotation must not fall beyond the retained payload window');
  assert.equal(view.payloads.size,24);
},{saved}));

for(const saved of [false,true])test(`${saved?'Saved':'Deleted'} exact Rotation previews reconcile the full list only at window boundaries`,()=>fixture(async({view,state})=>{
  const scan=view.paint.bind(view);
  let scans=0;
  view.paint=()=>{scans++;return scan();};
  view.observedBehind=true;
  state.requests.length=0;
  await view.loadWindow(24);
  assert.equal(state.requests.filter(request=>request.op==='rotation_get'&&request.preview_revision).length,24);
  assert.equal(view.payloads.size,24);
  assert.equal(scans,2);
},{saved}));

for(const saved of [false,true])for(const visible of [false,true])test(`${saved?'Saved':'Deleted'} deferred preview growth ${visible?'keeps the visible caret on screen':'does not reclaim a manually scrolled-away caret'}`,()=>fixture(async({view,owner})=>{
  const record=view.rows.get(view.filtered()[32].id);let grown=false;
  Object.assign(view.list,{scrollTop:420,clientHeight:400,clientTop:0,getBoundingClientRect:()=>({top:0,bottom:400,height:400})});
  record.row.getBoundingClientRect=()=>({top:grown?650:visible?300:500,bottom:grown?800:visible?390:590,height:90});
  owner.workspace.shadowRoot.activeElement=record.choice;
  const paint=owner.board;owner.board=(...args)=>{grown=true;return paint(...args);};
  await view.loadWindow(24);
  assert.equal(grown,true);
  assert.equal(owner.workspace.shadowRoot.activeElement,record.choice);assert.equal(view.list.scrollTop,visible?820:420);
},{saved}));

for(const product of [null,'Note'])for(const count of [64,128,200])for(const saved of [false,true])test(`${product??'Flagship'} ${count} ${saved?'Saved deletes':'Deleted restores'} fence a coalesced preview burst and retain the survivor`,()=>fixture(async({view,owner,state})=>{
  const entered=deferred(),release=deferred(),releaseWrite=deferred();let held=false;
  state.hook=async request=>{
    if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}
    if(request.op==='execute')await releaseWrite.promise;
  };
  const entries=view.filtered(),survivor=entries.at(-1),row=view.rows.get(survivor.id).row;
  view.list.scrollTop=420;view.list.scrollLeft=13;
  const preview=view.loadWindow(24);await entered.promise;
  view.selection=new Set(entries.slice(0,count).map(entry=>entry.id));
  const action=view.lifecycle(saved?'delete':'restore');
  view.queueWindow(40);view.queueWindow(56);view.queueWindow(72);
  await deletedFlush();
  const pending=owner.working&&state.executions===0;
  release.resolve();releaseWrite.resolve();
  assert.equal(pending,true);
  if(saved){for(let i=0;i<300&&!view.review?.open;i++)await Promise.resolve();assert.equal(view.review?.open,true);view.review.querySelector('footer').children.at(-1).click();}
  await action;await preview;await view.windowTask;
  assert.equal(state.executions,Math.ceil(count/64));assert.equal(owner.refreshes,0);
  assert.equal(view.rows.get(survivor.id).row,row);assert.equal(view.list.scrollTop,420);assert.equal(view.list.scrollLeft,13);
  const firstExecute=state.requests.findIndex(request=>request.op==='execute');
  assert.equal(state.requests.slice(1,firstExecute).some(request=>request.op==='rotation_get_batch'||request.op==='rotation_get'),false);
  assert.equal(owner.invalidations,0);assert.equal(owner.working,false);assert.equal(owner.client.unresolved,false);
},{saved,count:count+1,product}));

for(const saved of [false,true])test(`Large ${saved?'delete':'restore'} lost reply settles only its original after a pending preview`,()=>fixture(async({view,owner,state,client})=>{
  owner.purge=recordNode('dialog');
  const entered=deferred(),release=deferred();let held=false,receipt;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const carrier=client.hass.callWS;
  client.hass.callWS=async frame=>{
    const request=JSON.parse(frame.payload);
    if(request.op==='reconcile')return {payload:JSON.stringify({version:2,result:receipt})};
    const response=await carrier(frame);
    if(request.op==='execute'&&state.executions===2){const {delta,...original}=JSON.parse(response.payload).result;receipt=original;throw libraryError('library_unavailable');}
    return response;
  };
  const preview=view.loadWindow(24);await entered.promise;
  view.selection=new Set(view.filtered().slice(0,200).map(entry=>entry.id));
  const action=view.lifecycle(saved?'delete':'restore');view.queueWindow(56);await deletedFlush();release.resolve();
  if(saved){for(let i=0;i<300&&!view.review?.open;i++)await Promise.resolve();assert.equal(view.review?.open,true);view.review.querySelector('footer').children.at(-1).click();}
  await action;await preview;
  assert.equal(state.executions,2);assert.equal(client.pending.phase,'unknown');assert.match(owner.library.querySelector('[data-error]').textContent,/64 of 200/);
  const original=await client.reconcile();await owner.confirmRecovered(owner.library,original,()=>{});
  assert.equal(state.executions,2);assert.equal(owner.refreshes,1);assert.match(owner.library.querySelector('[data-error]').textContent,/128 of 200/);
  assert.equal(owner.bulkSequence,null);assert.equal(client.unresolved,false);assert.equal(owner.working,false);
},{saved,count:201}));
test('The Note Rotation diagnostic drops only the second confirmed batch and recovers without resend',()=>fixture(async({view,owner,state,client})=>{
  const originalLocation=Object.getOwnPropertyDescriptor(globalThis,'location');
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:'?vestahome_timing=1&vestahome_bulk_diagnostic=1'}});
  owner.purge=recordNode('dialog');
  owner.noteLibraryOpener=true;
  owner.boardPresentation={client};
  const diagnostic=new LibraryBulkDiagnostic(owner);
  const warn=console.warn,expectedWarnings=[];
  console.warn=(message,stage,kind,...rest)=>{
    if(message==='VestaHome read failure'&&stage==='library'&&kind==='read-failed')
      expectedWarnings.push(kind);
    else warn(message,stage,kind,...rest);
  };
  try{
    diagnostic.arm.click();
    const carrier=client.hass.callWS;
    client.hass.callWS=async frame=>{
      const request=JSON.parse(frame.payload);
      const response=await carrier(frame);
      if(request.op==='execute'&&state.executions===2){
        const {delta,...receipt}=JSON.parse(response.payload).result;
        state.original={sequence:request.token.sequence,receipt};
      }
      return response;
    };
    view.selection=new Set(view.filtered().map(entry=>entry.id));
    const action=view.lifecycle('delete');
    for(let i=0;i<300&&!view.review?.open;i++)await Promise.resolve();
    assert.equal(view.review?.open,true);
    view.review.querySelector('footer').children.at(-1).click();
    await action;
    assert.match(diagnostic.status.textContent,/Second batch reply discarded/);
    assert.deepEqual(expectedWarnings,['read-failed']);
    assert.equal(client.pending.phase,'unknown');
    assert.deepEqual(state.requests.filter(request=>request.op==='execute').map(request=>request.arguments.targets.length),[64,9]);
    const original=await client.reconcile();
    assert.equal(original.status,'committed');
    assert.match(owner.library.querySelector('[data-error]').textContent,/64 of 73/);
    await owner.getLibraryRecovery().confirmRecovered(owner.library,original,()=>{},owner.boardPresentation);
    assert.equal(owner.library.querySelector('[data-error]').textContent,'');
    assert.equal(owner.bulkSequence,null);
    assert.equal(state.requests.filter(request=>request.op==='reconcile').length,1);
    assert.equal(state.executions,2);
  }finally{
    console.warn=warn;
    diagnostic.disable();
    if(originalLocation)Object.defineProperty(globalThis,'location',originalLocation);
    else delete globalThis.location;
  }
},{saved:true,count:73,product:'Note',diagnosticNames:true}));
async function fixture(action,{saved=false,count=100,product=null,diagnosticNames=false}={}){return withRecordDom(async document=>{
  const f=await deletedFixture(document,count,product,{admin:diagnosticNames});
  if(saved){f.owner.view='saved';for(const row of f.state.entries)Object.assign(row,{trashed:false,deleted_utc:null});}
  if(diagnosticNames)f.state.entries.forEach((row,index)=>{row.name='Codex Note Rotation Move 20261209 '+String(index+1).padStart(3,'0');});
  await f.initialize();await f.view.selectSection('rotations');f.state.requests.length=0;await action(f);
});}

test('Saved and Deleted preview reads leave selection/actions enabled and yield the next exchange to foreground work',async()=>{
  for(const saved of [false,true])await fixture(async({view,owner,state,client})=>{
    const entered=deferred(),release=deferred();let held=false,done=false;
    state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
    const preview=view.loadWindow(24);await entered.promise;
    assert.equal(owner.working,false);assert.equal(view.rows.values().next().value.choice.disabled,false);
    const foreground=owner.run(owner.library,async check=>{await client.ownedPolicy();check();done=true;});
    await deletedFlush();assert.equal(done,false);release.resolve();await foreground;
    const operations=state.requests.map(request=>request.op);
    assert.equal(done,true);assert.equal(operations[0],'rotation_get_batch');assert.equal(operations[1],'policy');
    await preview;assert.equal(owner.invalidations,0);assert.equal(owner.client.pending,null);
  },{saved});
});

test('Rapid scroll requests coalesce to the latest window without publishing the obsolete window',()=>fixture(async({view,state,owner})=>{
  const entered=deferred(),release=deferred();let held=false;const painted=[],paint=view.paint.bind(view);
  view.paint=()=>{painted.push([...view.payloads.keys()]);return paint();};
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const pending=view.loadWindow(24);await entered.promise;
  view.queueWindow(40);view.queueWindow(56);view.queueWindow(72);release.resolve();await pending;await deletedFlush();await view.windowTask;
  const entries=view.filtered();assert.deepEqual([...view.payloads.keys()],entries.slice(72,96).map(row=>row.id));
  const batches=state.requests.filter(request=>request.op==='rotation_get_batch');
  assert.deepEqual(batches.map(request=>request.identities[0]),[entries[24].id,entries[72].id,entries[92].id]);
  assert.equal(painted.length,1);assert.equal(owner.invalidations,0);
}));

for(const saved of [false,true])test(`${saved?'Saved':'Deleted'} keyboard category preview never reclaims focus after navigation`,()=>fixture(async({view,owner,state,folder})=>{
  const entered=deferred(),release=deferred();state.hook=async request=>{if(request.op==='rotation_get_batch'){entered.resolve();await release.promise;}};
  const category=view.categories.querySelector(`[data-deleted-rotation-category="${folder}"]`);
  let categoryFocus=0;
  category.focus=()=>{categoryFocus++;owner.workspace.shadowRoot.activeElement=category;};
  const pending=view.selectCategory(folder,true);await entered.promise;
  assert.equal(view.category,folder);assert.ok(view.rows.size>0);assert.equal(owner.working,false);assert.equal(view.boardHeader.disabled,false);
  assert.equal(owner.workspace.shadowRoot.activeElement,category);
  const record=view.rows.values().next().value.choice;
  owner.workspace.shadowRoot.activeElement=record;
  release.resolve();await pending;assert.equal(view.category,folder);assert.equal(owner.invalidations,0);
  assert.equal(categoryFocus,1);assert.equal(owner.workspace.shadowRoot.activeElement,record);
},{saved}));

test('A foreground restore overtakes preview batches and retains receipt recovery for an unknown outcome',async()=>{
  for(const unknown of [false,true])await fixture(async({view,owner,state,client})=>{
    const entered=deferred(),release=deferred();let held=false;
    state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
    const entries=view.filtered(),targets=entries.slice(0,2).map(entry=>entry.id),preview=view.loadWindow(24);await entered.promise;
    if(unknown){state.mode='unknown';state.failAt=1;}
    const action=view.lifecycle('restore',targets);await deletedFlush();release.resolve();await action;await preview;
    assert.equal(state.executions,1);assert.equal(state.requests.filter(request=>request.op==='prepare').length,1);
    const execute=state.requests.findIndex(request=>request.op==='execute');
    assert.equal(state.requests.slice(1,execute).some(request=>request.op==='rotation_get_batch'||request.op==='rotation_get'),false);
    assert.equal(owner.working,false);
    if(unknown){assert.equal(client.pending.phase,'unknown');assert.deepEqual(client.pending.descriptor.arguments.targets.map(row=>row.identity),targets);assert.equal(view.scope,null);assert.equal(view.payloads.size,0);assert.ok(owner.library.querySelector('[data-error]').textContent);}
    else{assert.equal(client.pending.phase,'committed');assert.equal(client.unresolved,false);assert.equal(view.scope.generation,'101');assert.equal(targets.some(id=>view.rows.has(id)),false);assert.equal(owner.refreshes,0);assert.equal(owner.invalidations,0);}
  });
});

test('A preview queued behind another exchange is retired before foreground dispatch, without an extra preview call',()=>fixture(async({view,owner,state,client})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='policy'&&!held){held=true;entered.resolve();await release.promise;}};
  const carrier=client.ownedPolicy();await entered.promise;const preview=view.loadWindow(24);
  const foreground=owner.run(owner.library,async check=>{await client.ownedPolicy();check();});
  release.resolve();await carrier;await foreground;
  assert.equal(state.requests.slice(0,2).every(request=>request.op==='policy'),true);
  await preview;assert.equal(owner.invalidations,0);
}));

test('Background preview publication preserves selection, category, scroll and row focus without foreground cleanup',()=>fixture(async({view,state,owner})=>{
  const entry=view.filtered()[5],record=view.rows.get(entry.id);view.select(entry);view.list.scrollTop=420;view.list.scrollLeft=19;owner.workspace.shadowRoot.activeElement=record.choice;
  const workOwner={};owner.workOwner=workOwner;const draft=owner.editorDraft;
  await view.loadWindow(24);
  assert.deepEqual([...view.selection],[entry.id]);assert.equal(view.category,'');assert.equal(view.rows.get(entry.id),record);
  assert.equal(view.list.scrollTop,420);assert.equal(view.list.scrollLeft,19);assert.equal(owner.workspace.shadowRoot.activeElement,record.choice);
  assert.equal(owner.workOwner,workOwner);assert.equal(owner.editorDraft,draft);assert.equal(state.executions,0);
}));

test('Latest scroll work defers behind an existing foreground queue and resumes after it drains',()=>fixture(async({view,owner,state})=>{
  owner.carouselMutations={active:{id:'board'},pending:[{}]};view.queueWindow(24);view.queueWindow(48);await deletedFlush();
  assert.equal(state.requests.length,0);assert.equal(view.pendingWindow,48);
  owner.carouselMutations.active=null;owner.carouselMutations.pending=[];view.sync();await view.windowTask;
  assert.equal(state.requests.filter(request=>request.op==='rotation_get_batch')[0].identities[0],view.filtered()[48].id);
  assert.equal(view.payloads.size,24);
}));

test('Superseded category reads publish only the latest choice, including returning to the current category',async()=>{
  for(const cancel of [false,true])await fixture(async({view,owner,state,folder,empty})=>{
    const entered=deferred(),release=deferred();let held=false;const firstRow=view.list.children[0];
    state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
    const pending=view.selectCategory(folder);await entered.promise;const latest=view.selectCategory(cancel?'':empty);release.resolve();
    await pending;await latest;assert.equal(view.category,cancel?'':empty);assert.equal(owner.invalidations,0);
    if(cancel){assert.equal(view.list.children[0].dataset.record,firstRow.dataset.record);assert.equal(view.rows.size,100);}
    else{assert.equal(view.rows.size,0);assert.equal(view.payloads.size,0);assert.deepEqual(state.requests.map(request=>request.op),['rotation_get_batch']);}
  });
});

test('A late failed preview after foreground retirement cannot blank rows or replace the foreground failure/recovery state',()=>fixture(async({view,owner,state,client})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;throw new Error('synthetic read failure');}};
  const rows=[...view.rows.values()],payloads=view.payloads,preview=view.loadWindow(24);await entered.promise;
  const active=deferred(),foreground=owner.run(owner.library,async check=>{await client.ownedPolicy();check();await active.promise;});
  release.resolve();await deletedFlush();assert.equal(owner.working,true);assert.equal(owner.invalidations,0);assert.equal(view.payloads,payloads);assert.equal(view.rows.values().next().value,rows[0]);
  active.resolve();await foreground;await preview;assert.equal(owner.invalidations,0);
}));

test('A foreground queue becoming active during a preview preserves the latest window for its eligibility wakeup',()=>fixture(async({view,owner,state})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const preview=view.loadWindow(24);await entered.promise;owner.carouselMutations={active:{id:'board'},pending:[]};release.resolve();await preview;
  assert.equal(view.pendingWindow,24);assert.equal(state.requests.length,1);assert.equal(owner.invalidations,0);
  owner.carouselMutations.active=null;view.sync();await view.windowTask;
  assert.deepEqual([...view.payloads.keys()],view.filtered().slice(24,48).map(entry=>entry.id));
}));

test('A resumed category request rechecks the replacement catalog when foreground work removed that category',()=>fixture(async({view,owner,state,folder})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const preview=view.selectCategory(folder);await entered.promise;
  await owner.run(owner.library,async check=>{
    state.generation++;state.categories=state.categories.filter(row=>row.id!==folder);state.entries=state.entries.filter(row=>row.category_id!==folder);
    const scope={...view.scope,generation:String(state.generation)},catalog={scope,categories:state.categories,entries:state.entries};
    const payloads=new Map([...view.payloads].filter(([,row])=>row.category_id!==folder));
    view.commit({epoch:view.epoch,catalog,category:'',payloads},check);
  });
  release.resolve();await preview;assert.equal(view.category,'');assert.equal(view.scope.generation,'101');assert.equal(owner.invalidations,0);
  assert.equal([...view.payloads.values()].some(row=>row.category_id===folder),false);assert.ok(view.payloads.size>0);
}));
