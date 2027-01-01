import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {recordSelection} from '../../custom_components/vestahome/frontend/record-navigation.js';
import {verifiedBulkBoardProjection} from '../../custom_components/vestahome/frontend/library-bulk-actions.js';

// Ownership/routing doubles only; native multi-click and focus remain pending.
function fixture() {
  const value=Object.create(LibraryPanel.prototype),nodes=new Map(),rows=[],events=[];
  const control=key=>{if(!nodes.has(key))nodes.set(key,{contains:()=>false,textContent:'',replaceChildren(...children){this.children=children;},focus(){events.push('cancel-focus');}});return nodes.get(key);};
  const library={open:true,dataset:{},querySelector:control,querySelectorAll:()=>rows},purge={open:true,dataset:{},querySelector:control,setAttribute(){},close(){events.push('close');this.open=false;}};
  const entries=['one','two','three'].map(id=>({id,name:'Board '+id,revision:'1',trashed:false,is_original:false,category_id:'saved',message:{synthetic:id}}));
  for(const entry of entries)rows.push({dataset:{item:entry.id},isConnected:true,getAttribute(key){return this[key];},setAttribute(key,value){this[key]=value;}});
  Object.assign(value,{library,purge,workspace:{isConnected:true},view:'saved',pageEntries:entries,pageScope:{generation:'8',category_id:null,users_only:true},savedSelection:new Set(['one','two']),undo:[],epoch:1,librarySession:1,
    client:{unresolved:false,catalog:true,page:async(op,args)=>{events.push({op,args});return {generation:'8'};},get:async id=>entries.find(entry=>entry.id===id)}});
  value.run=async(_dialog,op)=>op(()=>{});value.show=dialog=>{assert.equal(dialog,purge);events.push('show');};value.buttons=value.closeInlineSaved=value.drawGraphicColors=()=>{};value.board=()=>events.push('board');
  value.mutation=async(command,args)=>{events.push({command,args});return {affected:'2',references:[]};};value.categories=value.items=async()=>{};
  return {value,nodes,events,rows,entries};
}
async function documentRows(action) {
  const prior=globalThis.document;globalThis.document={createElement:()=>({textContent:''})};
  try{await action();}finally{if(prior===undefined)delete globalThis.document;else globalThis.document=prior;}
}

test('Saved Ctrl/Shift selection stays page bounded and clears before page replacement',()=>{
  const entries=['a','b','c','d'].map(id=>({id}));
  let selection=recordSelection(entries,[],'b');
  selection=recordSelection(entries,selection.identities,'d',{range:true,anchor:selection.anchor});assert.deepEqual(selection.identities,['b','c','d']);
  selection=recordSelection(entries,selection.identities,'c',{toggle:true});assert.deepEqual(selection.identities,['b','d']);
  selection=recordSelection(entries,['off-page',...selection.identities],'a',{toggle:true});assert.deepEqual(selection.identities,['a','b','d']);
  const {value}=fixture();value.clearSelection();assert.equal(value.savedSelection.size,0);assert.equal(value.savedAnchor,null);assert.equal(value.selected,null);
});

test('Saved selection validates projected generation, supports toggling, and disables single-item ownership',async()=>{
  const {value,rows,entries,events}=fixture();value.savedSelection=new Set(['one']);value.savedAnchor='one';
  value.pageScope.authority={collection:'library',policy_revision:'1'};value.client.ownedPolicy=async()=>{events.push('policy');return {...value.pageScope.authority,generation:'8'};};
  await value.selectLibraryItem(entries[1],rows[1],{ctrlKey:true,detail:1});assert.deepEqual([...value.savedSelection],['one','two']);assert.equal(value.selected,null);assert.equal(rows[0]['aria-pressed'],'true');assert.equal(rows[1]['aria-pressed'],'true');
  assert.deepEqual(events,['policy']);
  await value.selectLibraryItem(entries[1],rows[1],{ctrlKey:true,detail:1});assert.equal(value.selected.id,'one');
});

test('Deleted Ctrl-toggle back to one board revalidates the remaining board for inline preview',async()=>{
  const {value,entries}=fixture(),painted=[];value.board=(_host,message)=>painted.push(message.synthetic);value.view='deleted';for(const entry of entries)entry.trashed=true;value.deletedSelection=new Set(['one','two']);value.deletedAnchor='one';
  value.pageScope.authority={collection:'library',policy_revision:'1'};value.client.ownedPolicy=async()=>({...value.pageScope.authority,generation:'8'});
  await value.selectDeletedItem(entries[1],{ctrlKey:true});assert.deepEqual([...value.deletedSelection],['one']);assert.equal(value.selected.id,'one');
  assert.deepEqual(painted,[]);
  value.deletedSelection=new Set(['one','two']);value.client.get=async id=>({...entries.find(entry=>entry.id===id),revision:id==='one'?'changed':'1'});
  let refreshed=false;value.refreshOwnedLibrary=async()=>{refreshed=true;};await value.selectDeletedItem(entries[1],{ctrlKey:true});assert.ok(refreshed);assert.equal(value.selected,null);
});

test('Committed batch refresh failure and recovered receipt never resubmit deletion',async()=>{
  const {value,nodes,events}=fixture();value.items=async()=>{throw {code:'library_unavailable'};};
  await value.finishBulkDeletion({affected:'2'},()=>{});assert.match(nodes.get('[data-error]').textContent,/committed.*do not repeat/);assert.equal(value.savedSelection.size,0);
  value.client.pending={descriptor:{command:'delete_selected'}};value.recordResult=()=>{};await value.confirmRecovered(value.purge,{affected:'2'},()=>{});assert.equal(events.some(event=>event.command),false);assert.equal(value.bulkCapture,null);assert.equal(events.at(-1),'close');
});

test('A failed refresh after a verified prefix reports how many boards moved and stops the remaining batches',async()=>{
  const {value,nodes}=fixture();
  value.bulkSequence={progress:()=>({completed:64,total:129,uncertain:false})};
  value.items=async(_cursor,_valid,_offset,options)=>{
    assert.match(options.committedDelete,/64 of 129 selected boards were moved to Deleted/);
    throw {code:'library_unavailable'};
  };
  assert.equal(await value.finishBulkDeletion({affected:'64'},()=>{}),false);
  assert.match(nodes.get('[data-error]').textContent,/remaining batches were stopped/);
});

test('Only an in-progress verified delete refresh carries the next batch scope',async()=>{
  for(const recovered of [false,true]){
    const {value,entries}=fixture();
    const scope={collection:'collection',policyRevision:'3',generation:'8'};
    const filters={category_id:null,trashed:false,users_only:true,recent:true};
    value.bulkSequence={progress:()=>({completed:64,total:129,uncertain:false})};
    value.items=async(_cursor,_valid,_offset,{deleteContinuation})=>{
      assert.deepEqual(deleteContinuation,recovered?null:{scope:{...scope,generation:'9'},filters});
    };
    await value.finishBulkDeletion({generation:'9'},()=>{},{scope,filters,entries},recovered);
  }
});

test('Single Saved Delete requests a scoped delta and keeps both survivors and rail without a reload',()=>documentRows(async()=>{
  const {value,entries}=fixture(),policy={collection:'x',policy_revision:'7',generation:'9'};
  Object.assign(value.client,{owned:true,ownedPolicy:async()=>policy});
  Object.assign(value.pageScope,{category_id:'saved',trashed:false,authority:policy});
  const [item,...survivors]=entries;
  value.selected=item;
  value.savedId='saved';
  value.categoryPage={generation:'8',counts:{active:'3',saved_active:'3'},entries:[]};
  value.drawCategoryRail=()=>{};
  value.items=value.categories=async()=>assert.fail('Single deletion reloaded the visible projection');
  const nodes=entries.map(entry=>({dataset:{savedRow:entry.id},remove(){this.removed=true;}}));
  value.library.querySelector('[data-items]').querySelectorAll=()=>nodes;
  value.mutation=async(command,args,check,options)=>{
    assert.equal(command,'delete');
    assert.deepEqual(args,{identity:item.id,revision:item.revision});
    assert.deepEqual(options,{requestDelta:true,expectedGeneration:'8',expectedCollection:'x',expectedPolicyRevision:'7'});
    return {status:'committed',generation:'9',affected:null,references:[{id:item.id,revision:'2'}],delta:{
      format:1,collection:'x',base_generation:'8',generation:'9',policy_revision:'7',category_order:null,
      entries:[{...item,revision:'2',trashed:true,device_type:'Flagship'}],
    }};
  };
  await value.changeItem('delete');
  assert.deepEqual(value.pageEntries,survivors);
  assert.equal(value.categoryPage.counts.active,'2');
  assert.equal(nodes[0].removed,true);
}));

for(const rotations of [null,[{id:'pruned',revision:'3',available:false}]]){
test(`Verified Saved board delete retains the surviving row, category and scroll without rereading the page (${rotations?'with':'without'} pruned rotations)`,()=>documentRows(async()=>{
  const {value,entries}=fixture(),policy={collection:'x',policy_revision:'7',generation:'9'};
  value.client.ownedPolicy=async()=>policy;
  Object.assign(value.pageScope,{category_id:'saved',trashed:false,authority:policy});
  value.savedId='saved';
  for(const entry of entries)Object.assign(entry,{can_delete:true,can_restore:false,can_purge:false});
  value.categoryPage={generation:'8',counts:{active:'3',saved_active:'3'},entries:[]};
  value.drawCategoryRail=()=>{};
  value.items=async()=>assert.fail('Verified delta did a page read');
  const list=value.library.querySelector('[data-items]');
  const nodes=entries.map(entry=>({dataset:{savedRow:entry.id},remove(){this.removed=true;}}));
  list.scrollTop=96;list.querySelectorAll=()=>nodes;
  const result={status:'committed',generation:'9',affected:'2',references:[],delta:{
    format:1,collection:'x',base_generation:'8',generation:'9',policy_revision:'7',category_order:null,
    entries:entries.slice(0,2).map((entry,position)=>({id:entry.id,revision:'2',position,deleted_utc:'2026-11-16T12:00:00Z'})),
    ...(rotations?{rotations}:{}),
  }};
  await value.finishBulkDeletion(result,()=>{},{generation:'8',entries:entries.slice(0,2)});
  assert.deepEqual(value.pageEntries,[entries[2]]);
  assert.deepEqual(nodes.map(node=>node.removed===true),[true,true,false]);
  assert.equal(value.categoryPage.counts.active,'1');
  assert.equal(value.pageScope.category_id,'saved');
  assert.equal(list.scrollTop,96);
  const projection=await verifiedBulkBoardProjection(value.client,value,{collection:'x',policyRevision:'7',generation:'9'},{category_id:'saved',trashed:false,users_only:true},[entries[2]],'delete',()=>{});
  assert.deepEqual(projection,[entries[2]]);
}));
}

test('A paginated Saved delete rereads one affected page and retains its category and scroll',()=>documentRows(async()=>{
  const {value,entries}=fixture(),policy={collection:'x',policy_revision:'7',generation:'9'},reads=[];
  value.client.owned=true;
  Object.assign(value.pageScope,{category_id:'saved',authority:policy,recent:true});
  value.savedId='saved';value.categoryPage={generation:'8',counts:{active:'5',saved_active:'5'},entries:[]};
  const anchor={collection_id:'x',generation:'8',position:'42',identity:'prior',scope:['catalog-user-items-recent','saved',false,'Flagship']};
  value.itemPageAnchor=anchor;value.itemPrevious=anchor;
  value.client.ownedPolicy=async()=>policy;
  const {trashed,...survivor}=entries[2];
  value.client.page=async(op,args)=>{reads.push({op,args});return {generation:'9',entries:[survivor],previous_cursor:{...anchor,generation:'9'},next_cursor:null};};
  value.drawCategoryRail=()=>{};value.drawItems=async()=>{};value.items=async()=>assert.fail('Verified delta did a full refresh');
  const list=value.library.querySelector('[data-items]');list.scrollTop=96;
  const result={status:'committed',generation:'9',affected:'2',references:[],delta:{
    format:1,collection:'x',base_generation:'8',generation:'9',policy_revision:'7',category_order:null,
    entries:entries.slice(0,2).map((entry,position)=>({id:entry.id,revision:'2',position,deleted_utc:'2026-11-16T12:00:00Z'})),
  }};
  await value.finishBulkDeletion(result,()=>{},{generation:'8',entries:entries.slice(0,2)});
  assert.equal(reads.length,1);assert.deepEqual(reads[0].args.cursor,{...anchor,generation:'9'});
  assert.deepEqual(value.pageEntries,[survivor]);assert.equal(value.categoryPage.counts.saved_active,'3');
  assert.equal(value.pageScope.category_id,'saved');assert.equal(list.scrollTop,96);
}));

for(const product of ['Note','Flagship'])for(const command of ['purge','purge_selected'])
test(product+' '+command+' refills one reverse Deleted page only while the reviewed scope remains current',async()=>{
  for(const scenario of ['retained','policy','last','retired']){
    const {value}=fixture(),authority={collection:'x',policy_revision:'7'},generation='9';
    const all=Array.from({length:35},(_,i)=>({id:'row-'+i,revision:'1',category_id:'saved',trashed:true,is_original:false}));
    const page=scenario==='last'?all.slice(0,1):all.slice(3),[removed]=page,reads=[];
    const anchor={collection_id:'x',generation:'8',position:'36',identity:'prior',
      scope:[product==='Note'?'catalog-user-items-recent':'catalog-items-recent','saved',true,product]};
    const scope={generation:'8',authority,trashed:true,recent:true,category_id:'saved'};
    const count=scenario==='last'?'1':'35';
    Object.assign(value,{view:'deleted',savedId:'saved',pageEntries:page,pageScope:scope,
      categoryPage:{generation:'8',counts:{active:'0',saved_active:'0',deleted:count,saved_deleted:count},entries:[]},
      itemBackwards:true,itemPageAnchor:anchor,itemPrevious:anchor,drawCategoryRail(){},drawItems(){},
      items:()=>assert.fail('unexpected aggregate refresh')});
    Object.assign(value.client,{product,pending:{descriptor:{command},policy:authority},
      ownedPolicy:async()=>({...authority,generation,policy_revision:scenario==='policy'&&reads.length?'8':'7'}),
      page:async(op,args)=>{
        reads.push(op);assert.equal(args.backwards,true);assert.equal(args.trashed,true);
        assert.deepEqual(args.cursor,{...anchor,generation});
        if(scenario==='retired')value.client.generation=1;
        return {generation,entries:[all[2],...page.slice(1)],previous_cursor:{...anchor,generation,identity:all[2].id},next_cursor:null};
      }});
    const batch=command==='purge_selected',result={status:'committed',generation,affected:batch?'1':null,references:[],
      delta:{format:1,...authority,base_generation:'8',generation,category_order:null,entries:[],
        ...(batch?{removed:[[removed.id,removed.revision]]}:{})}};
    const applied=await value.applyBoardLifecycleDelta([removed],command,result,()=>{});
    assert.equal(applied,scenario==='retained');assert.deepEqual(reads,scenario==='last'?[]:['page_items']);
    if(applied){
      assert.equal(value.pageEntries[0],all[2]);assert.ok(!value.pageEntries.includes(removed));
      assert.equal(value.categoryPage.counts.saved_deleted,'34');assert.equal(value.itemPrevious.generation,generation);
    }else{assert.equal(value.pageScope,scope);assert.equal(value.pageEntries,page);}
  }
});

test('A verified Deleted board restore keeps survivor rows, scroll and the selected category',()=>documentRows(async()=>{
  const {value,entries}=fixture(),policy={collection:'x',policy_revision:'7',generation:'9'};
  value.view='deleted';value.savedId='saved';value.pageScope={generation:'8',category_id:'saved',trashed:true,authority:policy};
  value.categoryPage={generation:'8',counts:{active:'0',deleted:'3',saved_active:'0',saved_deleted:'3'},entries:[]};
  value.client.ownedPolicy=async()=>policy;value.drawCategoryRail=()=>{};value.drawItems=async()=>{};
  const list=value.library.querySelector('[data-items]');list.scrollLeft=0;list.scrollTop=96;
  const result={generation:'9',affected:null,references:[{id:entries[0].id,revision:'2'}],delta:{
    format:1,collection:'x',base_generation:'8',generation:'9',policy_revision:'7',category_order:null,
    entries:[{...entries[0],revision:'2',trashed:false}],
  }};
  assert.equal(await value.applyBoardLifecycleDelta([entries[0]],'restore',result,()=>{}),true);
  assert.deepEqual(value.pageEntries,entries.slice(1));assert.equal(value.categoryPage.counts.saved_deleted,'2');
  assert.equal(value.pageScope.category_id,'saved');assert.equal(list.scrollTop,96);
}));

test('Restoring into a retired category requires fresh categories even with a namesake',async()=>{
  const {value,entries}=fixture(),policy={collection:'x',policy_revision:'7',generation:'9'};
  const board={...entries[0],category_id:'retired',category_name:'Birthday',trashed:true};
  value.view='deleted';value.savedId='saved';value.pageEntries=[board];
  value.pageScope={generation:'8',category_id:null,trashed:true,authority:policy};
  value.categoryPage={generation:'8',counts:{active:'0',deleted:'1',saved_active:'0',saved_deleted:'0'},
    entries:[{id:'replacement',name:'Birthday',active_count:'0',deleted_count:'0'}]};
  value.client.ownedPolicy=async()=>policy;value.drawCategoryRail=()=>{};value.drawItems=async()=>{};
  const result={generation:'9',affected:null,references:[{id:board.id,revision:'2'}],delta:{
    format:1,collection:'x',base_generation:'8',generation:'9',policy_revision:'7',category_order:null,
    entries:[{...board,revision:'2',trashed:false}],
  }};
  assert.equal(await value.applyBoardLifecycleDelta([board],'restore',result,()=>{}),false);
  assert.equal(value.categoryPage.generation,'8');
  assert.equal(value.categoryPage.entries[0].active_count,'0');
  assert.deepEqual(value.pageEntries,[board]);
});

function queuedDeleteFixture(){
  const {value,entries,rows}=fixture(),reads=[],policies=[],draws=[];
  const survivor={...entries[2],id:'survivor'},refill={...entries[2],id:'refill'};
  const authority={collection:'x',policy_revision:'7'};
  const anchor={collection_id:'x',generation:'8',identity:'prior',scope:['catalog-items','saved',false,'Flagship']};
  entries.push(survivor);
  const list=value.library.querySelector('[data-items]');
  rows.push({dataset:{item:survivor.id}});
  for(const row of rows)row.remove=()=>{rows.splice(rows.indexOf(row),1);};
  Object.assign(list,{scrollLeft:46,scrollTop:12,querySelectorAll:()=>rows});
  Object.assign(value,{view:'boards',savedId:'saved',galleryOffset:0,itemPageAnchor:anchor,itemPrevious:anchor,
    pageScope:{generation:'8',category_id:'saved',trashed:false,authority},
    categoryPage:{generation:'8',counts:{active:'5',deleted:'0',saved_active:'5',saved_deleted:'0'},entries:[]},
    thumbnailPayloads:new Map([[survivor.id,survivor]])});
  value.drawCategoryRail=()=>{};
  value.drawItems=async(_valid,position,items)=>draws.push({position,items});
  value.client.ownedPolicy=async()=>{policies.push(value.serverGeneration);return {...authority,generation:value.serverGeneration};};
  value.client.page=async(op,args)=>{
    reads.push({op,args});
    return {generation:value.serverGeneration,entries:[survivor,refill],previous_cursor:{...anchor,generation:value.serverGeneration},next_cursor:null};
  };
  value.client.boardDetails=async items=>{reads.push({op:'get_boards'});assert.deepEqual(items,[refill]);return [refill];};
  value.run=async(_dialog,operation)=>{await operation(()=>{});return true;};
  const deleteBoard=async(index,waiting)=>{
    const entry=entries[index],base=value.pageScope.generation,generation=String(BigInt(base)+1n);
    value.serverGeneration=generation;
    value.carouselMutations.pending=waiting?[{type:'board',action:'delete',ordinary:true,current:()=>true}]:[];
    const references=[{id:entry.id,revision:'2'}];
    return value.applyBoardLifecycleDelta([entry],'delete',{generation,references,affected:null,delta:{
      format:1,...authority,base_generation:base,generation,category_order:null,entries:[{...entry,revision:'2',trashed:true}],
    }},()=>{},true);
  };
  value.getCarouselMutations();
  return {value,deleteBoard,reads,policies,draws,survivor,refill,rows,list};
}

test('Three queued verified deletes remove cards immediately and refill the page and thumbnails once',async()=>{
  const {value,deleteBoard,reads,policies,draws,survivor,refill,rows,list}=queuedDeleteFixture();
  assert.equal(await deleteBoard(0,true),true);
  assert.equal(await deleteBoard(1,true),true);
  assert.deepEqual(rows.map(row=>row.dataset.item),['three','survivor']);
  assert.equal(value.categoryPage.counts.saved_active,'3');
  assert.deepEqual(reads,[]);
  assert.deepEqual(draws,[]);
  assert.equal(await deleteBoard(2,false),true);
  assert.deepEqual(reads.map(read=>read.op),['page_items','get_boards']);
  assert.equal(reads[0].args.cursor.generation,'11');
  assert.deepEqual(policies,['9','10','11']);
  assert.deepEqual(draws,[{position:{scrollLeft:46,preserveSelection:true},items:[survivor,refill]}]);
  assert.equal(value.pageScope.category_id,'saved');
  assert.equal(value.categoryPage.counts.saved_active,'2');
  assert.equal(list.scrollTop,12);
  assert.equal(value.deferredBoardDelete,null);
});

test('An aborted queued burst refills only when the original outcome is settled',async()=>{
  for(const unresolved of [true,false]){
    const {value,deleteBoard,reads,draws,rows}=queuedDeleteFixture();
    assert.equal(await deleteBoard(0,true),true);
    value.client.unresolved=unresolved;
    await value.finishDeferredBoardDelete();
    assert.deepEqual(rows.map(row=>row.dataset.item),['two','three','survivor']);
    assert.equal(reads.length,unresolved?0:2);
    assert.equal(draws.length,unresolved?0:1);
    assert.equal(value.deferredBoardDelete,null);
  }
});

function retainedDeleteFixture(){
  const fixture=queuedDeleteFixture(),{value,rows,reads,survivor,refill}=fixture;
  const extra=Array.from({length:5},(_,index)=>({...survivor,id:'keep'+index}));
  value.pageEntries.push(...extra);
  value.itemPageAnchor=null;value.itemPrevious=null;value.itemCursor=null;
  value.itemNext={collection_id:'x',generation:'8',position:'1',identity:extra.at(-1).id,scope:['catalog-items','saved',false,'Flagship']};
  value.categoryPage.counts={active:'9',deleted:'0',saved_active:'9',saved_deleted:'0'};
  value.client.owned=true;
  value.client.boardDetails=async(entries,generation)=>{
    reads.push({op:'get_boards',generation});
    return entries.map(entry=>[...value.pageEntries,refill].find(row=>row.id===entry.id));
  };
  extra.forEach(entry=>{const row={dataset:{item:entry.id},remove:()=>rows.splice(rows.indexOf(row),1)};rows.push(row);});
  return fixture;
}

test('Verified first-page deletes retain survivors and advance the untouched continuation without rereading the page',async()=>{
  const {value,deleteBoard,reads,policies,draws,list}=retainedDeleteFixture();
  assert.equal(await deleteBoard(0,true),true);
  assert.equal(await deleteBoard(1,true),true);
  assert.equal(await deleteBoard(2,false),true);
  assert.deepEqual(reads,[{op:'get_boards',generation:'11'}]);
  assert.deepEqual(policies,['9','10','11']);
  assert.equal(value.itemNext.generation,'11');assert.equal(value.itemNext.identity,'keep4');
  assert.deepEqual(value.pageEntries.map(row=>row.id),['survivor','keep0','keep1','keep2','keep3','keep4']);
  assert.deepEqual(draws[0].items.map(row=>row.id),['survivor','keep0','keep1','keep2']);
  assert.equal(value.railFocus,'saved');assert.equal(list.scrollTop,12);assert.equal(draws[0].position.scrollLeft,46);
});

test('Changed policy or generation never publishes retained-page settlement',async()=>{
  for(const field of ['policy_revision','generation']){
    const {value,deleteBoard,draws}=retainedDeleteFixture();
    value.client.ownedPolicy=async()=>({...value.pageScope.authority,generation:value.serverGeneration,[field]:'999'});
    assert.equal(await deleteBoard(0,false),false);
    assert.equal(value.pageScope.generation,'8');assert.deepEqual(draws,[]);
  }
});

test('Unproved continuation boundaries retain the affected-page read fallback',async()=>{
  for(const change of ['identity','generation','scope','backwards']){
    const {value,deleteBoard,reads}=retainedDeleteFixture();
    if(change==='backwards')value.itemBackwards=true;
    else value.itemNext={...value.itemNext,[change]:change==='scope'?['wrong','saved',false]:'wrong'};
    assert.equal(await deleteBoard(0,false),true);
    assert.equal(reads[0].op,'page_items',change);
  }
});
