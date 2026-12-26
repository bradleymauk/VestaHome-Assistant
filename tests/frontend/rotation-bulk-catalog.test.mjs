import test from 'node:test';
import assert from 'node:assert/strict';
import {deletedFixture} from './deleted-rotation-fixture.mjs';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

async function run(f,command){
  const work=f.view.lifecycle(command);
  if(command!=='restore'){
    for(let index=0;index<300&&!f.view.review?.open;index++)await Promise.resolve();
    assert.equal(f.view.review?.open,true);f.view.review.querySelector('footer').children.at(-1).click();
  }
  await work;
}
async function fixture(document,count,command='restore',product=null){
  const f=await deletedFixture(document,count+1,product);
  if(command==='delete'){f.owner.view='saved';for(const row of f.state.entries)Object.assign(row,{trashed:false,deleted_utc:null});}
  await f.initialize();await f.view.selectSection('rotations');
  f.owner.pageScope={generation:'100',authority:{collection:f.collection,policy_revision:'4'},category_id:null,trashed:command!=='delete',recent:true,users_only:command==='delete'};
  f.owner.categoryPage={generation:'100',entries:[],counts:{active:'7',deleted:'8'}};
  f.owner.itemNext={collection_id:f.collection,generation:'100',scope:[command==='delete'?'catalog-user-items-recent':'catalog-items-recent',null,command!=='delete'],position:'5',identity:f.root};
  f.owner.watchOwnedLibrary();
  f.view.selection=new Set(f.view.filtered().slice(0,count).map(row=>row.id));f.state.requests=[];f.view.list.scrollTop=420;
  return f;
}

for(const product of [null,'Note'])for(const retained of [true,false])
  test((product??'Flagship')+' lost delete settles only the reviewed draft revision with a '+(retained?'retained':'retired')+' sequence',()=>withRecordDom(async document=>{
    const f=await fixture(document,129,'delete',product);
    const {owner,view,state,client}=f,rows=view.filtered(),target=rows[64],suffix=rows[128];
    owner.purge=recordNode('dialog');
    const draft={entries:[{id:'edited'}],cleanDraft:'preserve',savedSelect:{value:target.id},client,
      saved:{id:target.id,revision:target.revision}};
    Object.assign(owner.rotation,draft);
    state.mode='unknown';state.failAt=2;
    await run(f,'delete');
    assert.equal(client.pending.phase,'unknown');assert.equal(owner.rotation.saved,draft.saved);
    if(!retained)owner.bulkSequence=null;
    const original=await client.reconcile();
    if(product==='Note'){
      owner.noteLibraryOpener=true;owner.boardPresentation={client};
      await owner.refreshRecoveredNoteRotations(original,()=>{});
    }else await owner.confirmRecovered(owner.library,original,()=>{});
    await view.windowTask;
    if(product==='Note')assert.equal(view.rows.has(suffix.id),true);
    assert.equal(owner.rotation.saved,null);assert.equal(owner.rotation.savedSelect.value,'');
    assert.equal(owner.rotation.entries,draft.entries);assert.equal(owner.rotation.cleanDraft,draft.cleanDraft);
    assert.equal(owner.bulkSequence,null);
    assert.equal(state.requests.filter(row=>row.op==='reconcile').length,1);
    for(const op of ['prepare','execute']){
      const writes=state.requests.filter(row=>row.op===op);
      assert.deepEqual(writes.map(row=>row.arguments.targets.length),[64,64]);
      assert.equal(writes.some(row=>row.arguments.targets.some(item=>item.identity===suffix.id)),false);
    }
    assert.equal(state.entries.find(row=>row.id===suffix.id).trashed,false);
  }));

for(const count of [128,129,200])for(const command of ['delete','restore','purge'])test(`${count} rotation ${command} reuses the verified catalog with fresh per-batch proof`,()=>withRecordDom(async document=>{
  const f=await fixture(document,count,command),survivor=f.view.filtered().at(-1),row=f.view.rows.get(survivor.id).row;
  await run(f,command);
  assert.equal(f.state.executions,Math.ceil(count/64));assert.equal(f.owner.refreshes,0);
  assert.equal(f.view.rows.get(survivor.id).row,row);assert.equal(f.view.list.scrollTop,420);
  assert.equal(f.owner.pageScope.generation,String(100+f.state.executions));assert.equal(f.owner.categoryPage.generation,f.owner.pageScope.generation);
  assert.equal(f.owner.itemNext.generation,f.owner.pageScope.generation);
  assert.deepEqual(f.owner.categoryPage.counts,{active:'7',deleted:'8'});assert.equal(f.owner.policyWatch.context.scope,f.owner.pageScope);
  assert.equal(f.state.requests.filter(request=>['rotation_items','rotation_categories'].includes(request.op)).length,0);
  // The post-confirmation purge proof also admits its first batch.
  assert.equal(f.state.requests.filter(request=>request.op==='policy').length,(command==='purge'?0:1)+3*Math.ceil(count/64));
  assert.equal(f.q('[data-error]').textContent,'');
}));

for(const mode of ['cursor','rail','authority'])test(`Unknown board ${mode} proof retains observation refresh fallback`,()=>withRecordDom(async document=>{
  const f=await fixture(document,129),scope=f.owner.pageScope;
  if(mode==='cursor')f.owner.itemNext={...f.owner.itemNext,scope:['other',null,true]};
  if(mode==='rail')f.owner.categoryPage.generation='99';
  if(mode==='authority')f.owner.pageScope.authority={...scope.authority,policy_revision:'3'};
  await run(f,'restore');assert.equal(f.state.executions,3);assert.equal(f.owner.pageScope,scope);
  assert.equal(f.owner.pageScope.generation,'100');assert.equal(f.owner.itemNext.generation,'100');
}));

test('Verified rotation-only settlement retires the old deferred observation context',()=>withRecordDom(async document=>{
  const f=await fixture(document,129),watch=f.owner.policyWatch,old=watch.context;
  watch.deferred={ticket:watch.ticket,context:old,policy:{generation:'101'}};
  await run(f,'restore');assert.equal(f.owner.refreshes,0);assert.equal(watch.deferred,null);
  assert.equal(watch.current(old),false);assert.equal(watch.context.scope,f.owner.pageScope);
}));

for(const mode of ['permission','revision','generation','authority','retired'])test(`Catalog ${mode} drift stops before the next rotation transaction`,()=>withRecordDom(async document=>{
  const f=await fixture(document,200);let changed=false;
  f.state.hook=request=>{
    if(changed||request.op!=='policy'||f.state.executions!==1)return;changed=true;
    if(mode==='generation')f.state.generation++;
    if(mode==='authority')f.state.revision='5';
    if(mode==='permission')f.view.catalog.entries.at(-1).can_restore=false;
    if(mode==='revision')f.view.catalog.entries.at(-1).revision='99';
    if(mode==='retired')f.owner.librarySession++;
  };
  // The last catalog row is the survivor; corrupt an unsubmitted selected row.
  const remaining=f.view.filtered()[100];
  if(['permission','revision'].includes(mode))f.state.hook=request=>{
    if(changed||request.op!=='policy'||f.state.executions!==1)return;changed=true;
    if(mode==='permission')remaining.can_restore=false;else remaining.revision='99';
  };
  await run(f,'restore');assert.equal(f.state.executions,1);
  if(mode==='retired')assert.equal(f.q('[data-error]').textContent,'');else assert.match(f.q('[data-error]').textContent,/64 of 200/);
}));

test('Catalog replacement during the fresh proof cancels rather than borrowing another projection',()=>withRecordDom(async document=>{
  const f=await fixture(document,129);let policies=0;
  f.state.hook=request=>{if(request.op==='policy'&&++policies===2)f.view.catalog={...f.view.catalog};};
  await run(f,'restore');assert.equal(f.state.executions,0);
}));

for(const mode of ['missing','scope','permissions','omitted-delta'])test(`${mode} uses a scoped Rotation metadata fallback`,()=>withRecordDom(async document=>{
  const f=await fixture(document,129);
  const survivor=f.view.filtered().at(-1).id;
  if(mode==='missing')f.view.catalog={...f.view.catalog,entries:f.view.catalog.entries.slice(1)};
  if(mode==='scope')f.view.catalog={...f.view.catalog,scope:{...f.view.scope,generation:'99'}};
  if(mode==='permissions'){
    let removed=false;f.state.hook=request=>{if(!removed&&request.op==='policy'){removed=true;delete f.view.catalog.entries[0].can_edit;}};
  }
  if(mode==='omitted-delta')f.state.mode='omit-delta';
  await run(f,'restore');assert.equal(f.state.executions,3);
  const pageReads=f.state.requests.filter(request=>request.op==='rotation_items');
  if(mode==='omitted-delta'){
    assert.ok(pageReads.length>0);
    assert.equal(f.owner.refreshes,0);
    assert.equal(f.view.scope.generation,String(f.state.generation));
    assert.deepEqual([...f.view.rows.keys()],[survivor]);
  }else{
    assert.equal(pageReads.length,0);
    const exact=f.state.requests.filter(request=>request.op==='rotation_metadata_batch');
    assert.ok(exact.length>0);
    assert.ok(exact.every(request=>request.identities.length<=20));
    assert.ok(exact.every(request=>!request.identities.includes(survivor)));
  }
}));
