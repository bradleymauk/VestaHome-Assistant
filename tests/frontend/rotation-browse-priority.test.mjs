import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {deletedFixture,deletedFlush} from './deleted-rotation-fixture.mjs';
import {RotationBrowser} from '../../custom_components/vestahome/frontend/rotation-browser.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';

const deferred=()=>{let resolve;const promise=new Promise(yes=>resolve=yes);return {promise,resolve};};
async function fixture(action){return withRecordDom(async document=>{
  const {owner,state,client,folder,root}=await deletedFixture(document,100);
  for(const row of state.entries)Object.assign(row,{trashed:false,deleted_utc:null,available:true});
  owner.view='boards';
  const host=recordNode('section'),rail=recordNode('nav'),savedSelect=recordNode('select');owner.library.append(host,rail,savedSelect);
  const editor=owner.rotation=Object.assign(Object.create(RotationEditor.prototype),{owner,host:recordNode(),savedSelect,active:true,epoch:1,
    entries:[{draft:'preserved'}],rotationsNav:{open:true},boardsNav:{open:false},scope:'browse',pending:null,
    sync(){this.browser?.sync();},retryRotationBrowse(){owner.refreshes++;}});
  editor.navigation=new RotationNavigation(rail,savedSelect,()=>editor.browse());
  editor.navigation.update(state.categories,state.entries,{collection:state.collection,generation:String(state.generation),policyRevision:state.revision});
  const browser=editor.browser=new RotationBrowser(editor,host);
  owner.buttons=()=>browser.sync();
  await browser.read(()=>{});state.requests.length=0;
  await action({owner,state,client,editor,browser,host,folder,root});
});}

test('Clicking a Browse rotation retains focus and the open Rotations expander',()=>fixture(async({editor,owner,host})=>{
  const row=host.querySelector('[data-record]'),choice=row.querySelector('.record-row-select');
  editor.sync=()=>assert.fail('Browse selection must not resync editor navigation');
  choice.focus=()=>{owner.workspace.shadowRoot.activeElement=choice;};
  row.onclick({target:choice});
  assert.equal(editor.savedSelect.value,row.dataset.record);
  assert.equal(row.dataset.selected,'true');
  assert.equal(owner.workspace.shadowRoot.activeElement,choice);
  assert.equal(editor.rotationsNav.open,true);
  assert.equal(editor.boardsNav.open,false);
}));

test('A bottom-edge scroll deferred by foreground work resumes once without rereading retained definitions',()=>fixture(async({browser,owner,state,host})=>{
  const list=host.querySelector('.rotation-browser-rows');list.clientHeight=400;list.scrollHeight=800;list.scrollTop=400;
  const first=host.querySelector('[data-record]');owner.working=true;browser.more();browser.more();assert.equal(browser.extent,20);assert.equal(state.requests.length,0);
  owner.working=false;browser.sync();await deletedFlush();await browser.previewTask;
  assert.equal(browser.records.size,40);assert.equal(host.querySelector('[data-record]'),first);assert.equal(list.scrollTop,400);
  assert.equal(state.requests.filter(request=>request.op==='rotation_get_batch').length,1);assert.equal(host.querySelector('[data-rotation-page]'),null);
}));

test('Browse page reads leave verified rows interactive and yield the next exchange to a foreground action',()=>fixture(async({editor,browser,owner,state,client,host})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const row=browser.records.values().next().value,button=host.querySelector('.record-row-select');browser.offset=20;
  const preview=editor.browse({reset:false});await entered.promise;
  assert.equal(owner.working,false);assert.equal(button.disabled,false);assert.equal(browser.current(row),true);
  const foreground=owner.run(owner.library,async check=>{await client.ownedPolicy();check();});release.resolve();await foreground;
  assert.deepEqual(state.requests.slice(0,2).map(request=>request.op),['rotation_get_batch','policy']);
  await preview;assert.equal(owner.invalidations,0);
}));

test('A temporary Rotation Browse lock preserves appearance only under verified authority',()=>fixture(async({editor,browser,host})=>{
  const choice=host.querySelector('.record-row-select');
  assert.equal(choice.disabled,false);
  editor.refreshPending=true;
  browser.sync();
  assert.equal(choice.disabled,true);
  assert.equal(choice.dataset.retainedReadControl,'');
  browser.verified=null;
  browser.sync();
  assert.equal(choice.disabled,true);
  assert.equal(choice.dataset.retainedReadControl,undefined);
}));

test('Rapid Browse page/category requests publish only the final requested page',()=>fixture(async({editor,browser,state,folder})=>{
  const entered=deferred(),release=deferred();let held=false;const painted=[],read=browser.row.bind(browser);
  browser.row=value=>{painted.push(value.id);return read(value);};
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  browser.offset=20;const first=editor.browse({reset:false});await entered.promise;
  browser.offset=40;editor.browse({reset:false});editor.navigation.select(folder);browser.offset=20;const last=editor.browse({reset:false});
  release.resolve();await first;await last;
  const expected=editor.navigation.byCategory.get(folder).slice(20,40).map(row=>row.id);
  assert.deepEqual([...browser.records.keys()],expected);assert.deepEqual(painted,expected);
  assert.equal(state.requests.filter(request=>request.op==='rotation_get_batch').length,2);assert.equal(editor.navigation.selected,folder);assert.equal(browser.offset,20);
}));

test('An obsolete failed Browse read cannot blank the currently verified rows during foreground work',()=>fixture(async({editor,browser,host,owner,state,client})=>{
  const entered=deferred(),release=deferred(),active=deferred();let held=false;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;throw Error('synthetic read failure');}};
  const row=host.querySelector('[data-record]');browser.offset=20;const preview=editor.browse({reset:false});await entered.promise;
  const foreground=owner.run(owner.library,async check=>{await client.ownedPolicy();check();await active.promise;});
  release.resolve();await deletedFlush();assert.equal(host.querySelector('[data-record]'),row);assert.equal(owner.working,true);assert.equal(owner.invalidations,0);
  active.resolve();await foreground;await preview;
}));

test('Same-page background refresh preserves current selection, keyed focus, both scroll axes and editor draft',()=>fixture(async({editor,browser,owner,state,host})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const record=browser.records.values().next().value,draft=editor.entries,list=host.querySelector('.rotation-browser-rows'),row=host.querySelector('[data-record]'),choice=row.querySelector('.record-row-select');
  editor.savedSelect.value=record.id;owner.workspace.shadowRoot.activeElement=choice;list.scrollTop=317;list.scrollLeft=23;
  choice.focus=options=>{assert.equal(options.preventScroll,true);owner.workspace.shadowRoot.activeElement=choice;};
  const preview=editor.browse({reset:false});await entered.promise;list.scrollTop=419;release.resolve();await preview;
  assert.equal(editor.savedSelect.value,record.id);assert.equal(editor.entries,draft);assert.equal(host.querySelector('[data-record]'),row);assert.equal(owner.workspace.shadowRoot.activeElement,choice);
  assert.equal(list.scrollTop,419);assert.equal(list.scrollLeft,23);assert.equal(owner.working,false);
}));

test('A held scroll extension retains current rows and coalesces repeated boundary events',()=>fixture(async({browser,host,state})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const first=[...browser.records.keys()],list=host.querySelector('.rotation-browser-rows');list.clientHeight=400;list.scrollHeight=800;list.scrollTop=400;
  const preview=browser.more();await entered.promise;assert.equal(browser.more(),undefined);assert.deepEqual([...browser.records.keys()],first);release.resolve();await preview;
  assert.equal(browser.offset,0);assert.equal(browser.records.size,40);assert.equal(list.scrollTop,400);assert.equal(host.querySelector('[data-rotation-page]'),null);
}));

test('A queued Browse read retires before dispatch and background work defers behind foreground mutations',()=>fixture(async({editor,browser,owner,state,client})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='policy'&&!held){held=true;entered.resolve();await release.promise;}};
  const admitted=client.ownedPolicy();await entered.promise;browser.offset=20;const preview=editor.browse({reset:false});
  const foreground=owner.run(owner.library,async check=>{const row=await client.transport('request',{version:2,op:'rotation_metadata',collection:state.collection,identity:state.entries[0].id});check();assert.equal(row.id,state.entries[0].id);});release.resolve();await admitted;await foreground;
  assert.deepEqual(state.requests.slice(0,2).map(request=>request.op),['policy','rotation_metadata']);await preview;
  state.requests.length=0;const queue=owner.getCarouselMutations();queue.active={id:'board'};queue.pending.push({});browser.offset=40;editor.browse({reset:false});browser.offset=60;editor.browse({reset:false});await deletedFlush();assert.equal(state.requests.length,0);
  owner.carouselMutations.active=null;owner.carouselMutations.pending=[];browser.sync();await browser.previewTask;assert.equal(browser.offset,60);assert.equal(browser.records.size,20);
}));

test('Changed navigation generation disables retained actions until the new Browse closing proof',()=>fixture(async({editor,browser,state,host})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.generation++;editor.navigation.update(state.categories,state.entries,{collection:state.collection,generation:String(state.generation),policyRevision:state.revision});
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const old=browser.records.values().next().value,preview=editor.browse({reset:false});await entered.promise;
  assert.equal(browser.current(old),false);assert.equal(host.querySelector('.record-row-select').disabled,true);assert.equal(host.querySelector('[data-rotation-row-edit]').disabled,true);
  release.resolve();await preview;assert.equal(browser.current(browser.records.values().next().value),true);assert.equal(host.querySelector('.record-row-select').disabled,false);
}));

test('Foreground unknown mutation results retain the exact receipt and cannot be replayed by Browse cleanup',()=>fixture(async({editor,browser,owner,state,client})=>{
  const entered=deferred(),release=deferred();let held=false;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const targets=state.entries.slice(0,2).map(row=>({identity:row.id,revision:row.revision}));state.mode='unknown';state.failAt=1;
  browser.offset=20;const preview=editor.browse({reset:false});await entered.promise;
  const original={operation:'retained-publication',collection:state.collection};editor.pending=original;
  const foreground=owner.run(owner.library,async check=>{await client.mutate('rotation_delete_selected',{targets},{expectedGeneration:'100',expectedCollection:state.collection,expectedPolicyRevision:state.revision,requestDelta:true});check();});
  release.resolve();await foreground;await preview;
  assert.equal(state.executions,1);assert.equal(client.pending.phase,'unknown');assert.deepEqual(client.pending.descriptor.arguments.targets,targets);assert.equal(editor.pending,original);
  assert.equal(state.requests.filter(request=>request.op==='prepare').length,1);assert.equal(owner.working,false);
}));

test('Closing or switching out of Browse retires pending pages without late publication',async()=>{
  for(const mode of ['close','boards'])await fixture(async({editor,browser,owner,state,host})=>{
    const entered=deferred(),release=deferred();let held=false;
    state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
    browser.offset=20;const preview=editor.browse({reset:false});await entered.promise;
    if(mode==='close')owner.library.open=false;else editor.rotationsNav.open=false;browser.clear();release.resolve();await preview;
    assert.equal(host.children.length,0);assert.equal(browser.records.size,0);assert.equal(host.getAttribute('aria-busy'),null);assert.equal(owner.working,false);
  });
});

test('A retained row remains selectable for Edit after a pending category narrows the hidden selector',()=>fixture(async({editor,browser,state,folder})=>{
  let selected=editor.savedSelect.value;
  Object.defineProperty(editor.savedSelect,'value',{configurable:true,get:()=>selected,set:value=>{selected=editor.savedSelect.options.some(option=>option.value===value)?value:'';}});
  const entered=deferred(),release=deferred();let held=false,edited=null;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const old=browser.records.values().next().value,preview=editor.navigation.select(folder);await entered.promise;
  editor.load=()=>{edited=editor.savedSelect.value;};browser.edit(old);assert.equal(edited,old.id);assert.equal(editor.savedSelect.value,old.id);
  release.resolve();await preview;
}));

test('A canceled native drag wakes a preview deferred during the gesture without changing the draft',()=>fixture(async({editor,browser,state,host})=>{
  const entered=deferred(),release=deferred();let held=false;const draft=editor.entries;
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const row=host.querySelector('[data-record]'),value=browser.records.values().next().value;browser.offset=20;const preview=editor.browse({reset:false});await entered.promise;
  browser.startDrag(value,row,{target:row,dataTransfer:{clearData(){},setData(){}},stopPropagation(){},preventDefault(){assert.fail('Verified drag rejected');}});
  release.resolve();await preview;assert.equal(browser.previewPending.offset,20);assert.equal(state.requests.length,1);
  browser.finishDrag();await browser.previewTask;assert.equal(browser.offset,20);assert.equal(browser.records.size,20);assert.equal(editor.entries,draft);
}));

test('A foreground action stops the remaining suffix of a byte-limited Browse batch',()=>fixture(async({editor,browser,state,owner,client})=>{
  const entered=deferred(),release=deferred();let held=false;state.previewLimit=1;
  state.hook=async request=>{
    if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}
    if(request.op==='policy')state.previewLimit=undefined;
  };
  browser.offset=20;const preview=editor.browse({reset:false});await entered.promise;
  const action=owner.run(owner.library,async check=>{await client.ownedPolicy();check();});release.resolve();await action;
  assert.deepEqual(state.requests.slice(0,2).map(request=>request.op),['rotation_get_batch','policy']);await preview;
  assert.equal(state.requests.filter(request=>request.op==='rotation_get_batch').length,2);assert.equal(browser.records.size,20);
}));

test('Current Browse preserves verified metadata through stale and malformed previews and clears on authority loss',async()=>{
  for(const mode of ['generation','authority','malformed'])await fixture(async({editor,browser,state,host,owner})=>{
    const entered=deferred(),release=deferred();let held=false;
    state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}if(request.op==='policy'&&mode==='authority')state.revision='5';};
    browser.offset=20;const preview=editor.browse({reset:false});await entered.promise;
    if(mode==='generation')state.generation++;
    if(mode==='malformed')state.entries[20].definition={invalid:true};
    release.resolve();
    await preview;
    if(mode!=='authority'){
      assert.equal(browser.records.size,20);
      assert.ok(host.querySelector('[data-record]'));
      assert.ok([...browser.records.values()].every(row=>!row.definition&&!browser.current(row)));
    }else{
      assert.equal(browser.records.size,0);
      assert.equal(host.querySelector('[data-record]'),null);
    }
    assert.equal(host.getAttribute('aria-busy'),null);
    assert.equal(owner.refreshes,mode==='generation'?1:0);assert.equal(state.executions,0);
    assert.equal(owner.invalidations,mode==='authority'?1:0);
    if(mode==='malformed')assert.ok(owner.library.querySelector('[data-error]').textContent);
  });
});

test('The fixed Browse target keeps keyboard focus and the scrolling list keeps its position',()=>fixture(async({editor,browser,owner,host})=>{
  const home=recordNode(),label=recordNode('label'),target=recordNode('select');label.append(target);home.append(label);owner.library.append(home);editor.target=target;target.value='board';
  await editor.browse({reset:false});const list=host.querySelector('.rotation-browser-rows');list.scrollTop=219;list.scrollLeft=31;owner.workspace.shadowRoot.activeElement=target;
  home.insertBefore=()=>assert.fail('The shared footer must never be reparented during Browse.');
  await editor.browse({reset:false});assert.equal(owner.workspace.shadowRoot.activeElement,target);assert.equal(label.parentElement,home);assert.equal(list.scrollTop,219);assert.equal(list.scrollLeft,31);assert.equal(browser.authorized(),true);
}));

test('Browse edit, copy and direct mutations share the active product command scope',()=>fixture(async({editor,browser,client,owner,host})=>{
  const row=browser.records.values().next().value;
  const edit=host.querySelector('[data-rotation-row-edit]'),copy=host.querySelector('[data-rotation-row-copy]');
  const active={working:false,client:{unresolved:false}};
  Object.defineProperty(editor,'actionScope',{get:()=>active});
  const original=owner.client;
  const queue=owner.getCarouselMutations;
  owner.getCarouselMutations=undefined;
  owner.client={...client,unresolved:true};
  try{
    browser.sync();
    assert.deepEqual([edit.disabled,copy.disabled],[false,false]);
    assert.deepEqual([browser.canEdit(row),browser.canCopy(row)],[true,true]);
    assert.equal(browser.canQueue(row,'delete'),true);
    active.client.unresolved=true;
    browser.sync();
    assert.deepEqual([edit.disabled,copy.disabled],[true,true]);
    assert.deepEqual([browser.canEdit(row),browser.canCopy(row)],[false,false]);
    assert.equal(browser.canQueue(row,'delete'),false);
  }finally{owner.client=original;owner.getCarouselMutations=queue;}
}));

test('Exact Rotation preview hydration retains the focused row and scroll position',()=>fixture(async({editor,browser,owner,host})=>{
  const verified=browser.records.values().next().value;
  const {definition,occurrences,...metadata}=verified;
  browser.paintRows([metadata],editor.navigation.selected,false);
  const row=host.querySelector('[data-record]'),control=row.querySelector('.record-row-select'),list=row.parentElement;
  owner.workspace.shadowRoot.activeElement=control;
  list.scrollTop=137;list.scrollLeft=9;
  browser.paintPreview(metadata,{...metadata,definition,occurrences});
  assert.equal(host.querySelector('[data-record]'),row);
  assert.equal(row.querySelector('.record-row-select'),control);
  assert.equal(owner.workspace.shadowRoot.activeElement,control);
  assert.deepEqual([list.scrollTop,list.scrollLeft],[137,9]);
  assert.equal(row.querySelector('[data-rotation-preview]').tag,'div');
  const hydrated=browser.records.get(metadata.id);
  browser.paintPreview(hydrated,metadata);
  assert.equal(browser.records.get(metadata.id),metadata);
  assert.equal(browser.current(metadata),false);
  assert.equal(browser.carousels.has(metadata.id),false);
  assert.equal(row.querySelector('[data-rotation-preview]').tag,'p');
  assert.equal(row.querySelector('[data-rotation-timing]'),null);
  assert.equal(row.querySelector('.record-row-select'),control);
  assert.equal(owner.workspace.shadowRoot.activeElement,control);
  assert.deepEqual([list.scrollTop,list.scrollLeft],[137,9]);
  browser.paintPreview(hydrated,verified);
  assert.equal(browser.records.get(metadata.id),metadata);
}));

test('A captured preview for the selected Rotation cannot publish after that Rotation moves', {timeout:5000},
  ()=>fixture(async({editor,browser,state,client,folder,root})=>{
    editor.navigation.select(root);
    await editor.browse();
    const selected=browser.records.values().next().value;
    assert.equal(selected.category_id,root);
    browser.select(selected);
    const published=[];
    editor.publish=value=>published.push(value);
    editor.publishFromFooter();
    assert.deepEqual(published,[selected]);
    published.length=0;

    const entered=deferred(),release=deferred(),previousCall=client.hass.callWS;
    client.hass.callWS=async function(frame){
      const result=await previousCall.call(this,frame);
      const request=frame.payload&&JSON.parse(frame.payload);
      if(request?.op==='rotation_get_batch'&&request.identities.includes(selected.id)){
        entered.resolve();
        await release.promise;
      }
      return result;
    };
    const pending=editor.browse({reset:false});
    const latePaints=[];
    try{
      await entered.promise;
      const paintRows=browser.paintRows.bind(browser);
      browser.paintRows=(values,...args)=>{
        latePaints.push(...values.filter(row=>row.id===selected.id&&row.definition&&row.revision===selected.revision));
        return paintRows(values,...args);
      };
      state.generation++;
      state.entries=state.entries.map(row=>row.id===selected.id
        ? {...row,category_id:folder,revision:String(BigInt(row.revision)+1n)} : row);
      editor.navigation.update(state.categories,state.entries,
        {collection:state.collection,generation:String(state.generation),policyRevision:state.revision});
      browser.sync();
      editor.publishFromFooter();
      assert.equal(published.length,0);
    }finally{
      client.hass.callWS=previousCall;
      release.resolve();
      await pending;
    }
    assert.deepEqual(latePaints,[]);
    assert.equal(browser.current(selected),false);
    editor.publishFromFooter();
    assert.equal(published.length,0);
    await editor.browse();
    assert.equal(browser.records.has(selected.id),false);
    editor.navigation.select(folder);
    await editor.browse();
    const moved=browser.records.get(selected.id);
    assert.equal(moved.category_id,folder);
    assert.equal(BigInt(moved.revision),BigInt(selected.revision)+1n);
    browser.select(moved);
    editor.publishFromFooter();
    assert.deepEqual(published,[moved]);
  }));

test('A navigation scope replaced during preview retires quietly and leaves old rows inert until a new proof',()=>fixture(async({editor,browser,owner,state,host})=>{
  const entered=deferred(),release=deferred();let held=false,runs=0;const run=owner.run.bind(owner);
  owner.run=(...args)=>{runs++;return run(...args);};
  state.hook=async request=>{if(request.op==='rotation_get_batch'&&!held){held=true;entered.resolve();await release.promise;}};
  const row=host.querySelector('[data-record]');browser.offset=20;const preview=editor.browse({reset:false});await entered.promise;
  state.generation++;editor.navigation.update(state.categories,[...state.entries],{collection:state.collection,generation:String(state.generation),policyRevision:state.revision});
  release.resolve();await preview;assert.equal(runs,0);assert.equal(host.querySelector('[data-record]'),row);assert.equal(browser.authorized(),false);assert.equal(row.querySelector('.record-row-select').disabled,true);
  await editor.browse({reset:false});assert.equal(browser.authorized(),true);assert.equal(runs,0);
}));
