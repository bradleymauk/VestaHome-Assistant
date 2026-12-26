import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {recordTabLoadFixture} from './record-tab-load-fixture.mjs';
import {refreshFixture} from './rotation-refresh-fixture.mjs';
import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';

const pages=state=>state.requests.filter(row=>row.op==='rotation_items');
const end=list=>Object.assign(list,{clientHeight:640,scrollHeight:1440,scrollTop:800,scrollLeft:3});
const scroll=async view=>{end(view.list);view.scroll();await view.windowTask;};
const selectAll=view=>view.key({target:view.rows.values().next().value.choice,key:'a',ctrlKey:true,preventDefault(){},stopPropagation(){}});
const count=(view,id)=>Number(view.categories.querySelector(`[data-deleted-rotation-category="${id}"]`).children[1].textContent);
async function records(document,product,saved=true,size=165,limit=32){
  const f=await recordTabLoadFixture(document,{saved,count:size,product});
  f.state.pageLimit=limit;
  await f.admit();f.state.requests=[];
  await f.view.selectSection('rotations');
  return f;
}

for(const product of ['Flagship','Note']){
  for(const saved of [true,false])test(`${product} ${saved?'Saved':'Deleted'} refills All when a shared Rotation folder disappears`,()=>withRecordDom(async document=>{
    const {view,state,owner,folder,root}=await records(document,product,saved);
    const draft=owner.editorDraft;
    await view.selectCategory(folder);
    state.generation++;
    state.categories=state.categories.filter(row=>row.id!==folder);
    for(const row of state.entries)if(row.category_id===folder)Object.assign(row,{category_id:root,revision:'3'});
    await view.openCatalog();
    assert.equal(view.category,'');assert.equal(count(view,''),165);assert.equal(view.rows.size,32);
    assert.ok(view.filtered().every(row=>row.category_id===root));
    assert.equal(view.categories.querySelector(`[data-deleted-rotation-category="${folder}"]`),null);
    assert.equal(owner.editorDraft,draft);assert.equal(state.executions,0);
  }));
  for(const saved of [true,false])test(`${product} ${saved?'Saved':'Deleted'} loads one recent Rotation page per demand with exact previews, counts and scoped peer refresh`,()=>withRecordDom(async document=>{
    const {view,state,owner,folder}=await records(document,product,saved);
    const draft=owner.editorDraft,first=view.filtered()[0];
    assert.equal(view.rows.size,32);
    assert.equal(pages(state).length,1);
    assert.equal(count(view,''),165);assert.equal(count(view,folder),82);
    assert.equal(state.requests.filter(row=>row.op==='rotation_get_batch').length,1);
    assert.equal(view.payloads.size,20);
    view.select(first);await scroll(view);
    assert.equal(view.rows.size,64);assert.equal(view.selection.has(first.id),true);
    assert.deepEqual([view.list.scrollTop,view.list.scrollLeft],[800,3]);
    assert.equal(pages(state).length,2);assert.ok(pages(state)[1].cursor);
    assert.equal(view.payloads.size,24);
    await view.selectCategory(folder);
    assert.equal(pages(state).length,3);assert.equal(view.rows.size,32);
    assert.equal(view.selection.size,0);assert.equal(view.list.scrollTop,0);
    assert.ok(view.filtered().every(row=>row.category_id===folder));
    const selected=view.filtered()[2];view.select(selected);
    state.generation++;
    const peer=state.entries.find(row=>row.id===selected.id);
    Object.assign(peer,{name:'Peer change',revision:'3'});
    state.entries.pop();
    await view.openCatalog();
    assert.equal(pages(state).length,4);
    assert.equal(view.rows.get(selected.id).entry.name,'Peer change');
    assert.equal(view.payloads.get(selected.id).revision,'3');
    assert.equal(view.selection.has(selected.id),true);assert.equal(count(view,''),164);
    assert.equal(count(view,folder),82);
    assert.ok(pages(state).slice(2).every(request=>request.category_id===folder&&!request.cursor));
    assert.ok(pages(state).every(request=>request.trashed===!saved&&(request.product??'Flagship')===product&&request.sort==='recent'));
    assert.equal(owner.editorDraft,draft);assert.equal(owner.refreshes,0);
    assert.equal(state.executions,0);
  }));

  test(`${product} compact peer moves rebase a partial Rotation page and counts without another metadata call`,()=>withRecordDom(async document=>{
    const {view,state,empty}=await records(document,product,true,165,100);
    const selected=view.filtered()[5];view.select(selected);
    state.requests=[];
    state.peerMoves=state.entries.slice(0,73).map(row=>{
      Object.assign(row,{revision:'3',category_id:empty});
      return {id:row.id,revision:row.revision,category_id:empty};
    });
    state.generation=173;
    state.moveFloors={[product==='Note'?'note_rotations':'rotations']:'100'};
    await view.openCatalog();
    assert.equal(pages(state).length,0);assert.equal(count(view,empty),73);assert.equal(count(view,''),165);
    assert.equal(view.rows.get(selected.id).entry.revision,'3');assert.equal(view.selection.has(selected.id),true);
    assert.equal(view.catalog.window.next.generation,'173');
    await scroll(view);
    assert.equal(pages(state).length,1);assert.equal(view.rows.size,165);
  }));

  test(`${product} select-all admits only the current filtered metadata at a closing proof and preserves bulk deltas`,()=>withRecordDom(async document=>{
    const {view,state,owner,folder}=await records(document,product,false,147);
    await view.selectCategory(folder);
    state.requests=[];await selectAll(view);
    assert.equal(view.selection.size,73);
    assert.equal(pages(state).length,2);
    assert.ok(state.requests.every(row=>row.op==='policy'||row.op==='rotation_items'&&row.category_id===folder));
    assert.equal(view.payloads.size,20);
    state.requests=[];await view.lifecycle('restore');
    assert.equal(state.executions,2);assert.equal(pages(state).length,0);
    assert.equal(view.rows.size,0);assert.equal(count(view,''),74);assert.equal(count(view,folder),0);
    assert.equal(owner.refreshes,0);
  }));

  test(`${product} verified removal rebases the partial Rotation continuation and preserves offscreen counts`,()=>withRecordDom(async document=>{
    const {view,state,root}=await records(document,product,false);
    const first=view.filtered()[0];state.requests=[];
    await view.lifecycle('restore',[first.id]);
    assert.equal(pages(state).length,0);assert.equal(view.rows.size,31);
    assert.equal(count(view,''),164);assert.equal(count(view,root),82);
    await scroll(view);
    assert.equal(pages(state).length,1);assert.equal(pages(state)[0].cursor.generation,'101');
    assert.equal(view.rows.size,63);assert.equal(view.rows.has(first.id),false);
  }));

  for(const problem of ['gap','duplicate','scope','generation','closing'])test(`${product} Rotation ${problem} discards the suffix and refills only the reviewed category`,()=>withRecordDom(async document=>{
    const {view,state,folder,owner}=await records(document,product);
    await view.selectCategory(folder);
    const selected=view.filtered()[0],draft=owner.editorDraft;
    view.select(selected);state.requests=[];
    state.pageReply=(page,request)=>{
      if(!request.cursor)return;
      if(problem==='gap')throw libraryError('stale_page');
      if(problem==='duplicate')page.entries[0]=selected;
      if(problem==='scope')page.next.scope='other';
      if(problem==='generation')page.generation='99';
      if(problem==='closing')state.generation++;
    };
    await scroll(view);
    assert.equal(pages(state).length,2);
    assert.ok(pages(state)[0].cursor);assert.equal(pages(state)[1].cursor,null);
    assert.ok(pages(state).every(request=>request.category_id===folder));
    assert.equal(view.rows.size,32);assert.equal(view.selection.has(selected.id),true);
    assert.equal(view.scope.generation,String(state.generation));
    assert.equal(count(view,''),165);assert.equal(view.list.scrollTop,800);
    assert.equal(owner.editorDraft,draft);assert.equal(owner.refreshes,0);assert.equal(state.executions,0);
  }));

  test(`${product} held Rotation continuation cannot publish after navigation or policy loss`,()=>withRecordDom(async document=>{
    for(const change of ['navigate','policy']){
      const {view,state,folder,owner}=await records(document,product);
      const entered=Promise.withResolvers(),release=Promise.withResolvers();
      state.hook=async request=>{if(request.op==='rotation_items'&&request.cursor){entered.resolve();await release.promise;}};
      const reading=scroll(view);await entered.promise;
      const switched=change==='navigate'?view.selectCategory(folder):null;
      if(change==='policy')state.revision='5';
      release.resolve();await reading;await switched;
      if(switched){
        assert.equal(view.category,folder);assert.equal(view.rows.size,32);
        assert.ok([...view.rows.values()].every(row=>row.entry.category_id===folder));
      }else{
        assert.equal(owner.invalidations,1);assert.equal(view.rows.size,0);
      }
      assert.equal(state.executions,0);
    }
  }));

  test(`${product} Browse appends one Rotation window without losing its draft, selection or counts`,()=>withRecordDom(async document=>{
    const {panel,editor}=await refreshFixture({browsing:true});
    const {client,state,collection,folder}=await recordTabLoadFixture(document,{saved:true,count:123,product});
    state.pageLimit=32;
    panel.client=client;panel.workspace._hass=client.hass;
    panel.reportLibraryReadFailure=error=>{throw error;};
    panel.pageScope={generation:'100',authority:{collection,policy_revision:'4'}};
    if(product==='Note'){
      panel.noteLibraryOpener={};
      const add=document.createElement('button');add.dataset.addRotationBoard='';editor.host.append(add);
      panel.boardPresentation={client,reviewPage:{connection:client.generation,collection,revision:'4',generation:'100'},
        selected:new Set(),visibleEntries:()=>[]};
    }
    const before=editor.draftSnapshot();
    await editor.refreshRotationBrowse();
    const nav=editor.navigation,browser=editor.browser;
    assert.equal(nav.items.length,32);assert.equal(pages(state).length,1);
    const list=browser.host.querySelector('.rotation-browser-rows');
    const first=browser.records.values().next().value;
    browser.select(first);end(list);await browser.more();
    assert.equal(nav.items.length,64);assert.equal(pages(state).length,2);
    assert.equal(browser.records.size,40);assert.equal(editor.savedSelect.value,first.id);
    assert.equal(list.scrollTop,800);
    assert.equal(Number(nav.host.children[0].children[1].textContent),123);
    await nav.select(folder);
    assert.equal(nav.items.length,32);assert.equal(pages(state).length,3);
    assert.equal(pages(state)[2].category_id,folder);
    assert.ok(nav.items.every(row=>row.category_id===folder));
    assert.equal(editor.draftSnapshot(),before);assert.equal(state.executions,0);
  }));
}
