import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

// Transport/DOM doubles exercise production admission without devices or a draft.
function fixture() {
  const first={id:'first',revision:'1',trashed:false,message:{bits:[]}},second={...first,id:'second'};
  const rows=[first,second].map(item=>({dataset:{item:item.id},setAttribute(name,value){this[name]=value;}}));
  const events=[],detail={};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{
    view:'boards',galleryReady:true,librarySession:1,selected:null,
    pageEntries:[first,second],pageScope:{generation:'7',category_id:null,trashed:false},
    library:{querySelector:()=>detail,querySelectorAll:()=>rows},
    client:{get:async id=>{events.push(id);return {...first,id};},page:async()=>({generation:'7'})},
    board:(host,message)=>events.push({host,message}),drawGraphicColors:()=>events.push('colors')
  });
  value.thumbnailScope=value.pageScope;
  value.thumbnailPayloads=new Map([[first.id,first]]);
  return {value,first,rows,events,detail};
}

test('Opening selection previews the first verified board and marks its whole card',async()=>{
  const {value,first,rows,events,detail}=fixture();
  await value.selectInitialLibraryItem(()=>{});
  assert.equal(value.selected.id,first.id);
  assert.deepEqual(rows.map(row=>row['aria-pressed']),['true','false']);
  assert.deepEqual(events,[{host:detail,message:first.message},'colors']);
});

test('Pending moves cannot become the first selection',()=>{
  const {value}=fixture(),second=value.pageEntries[1];
  value.thumbnailPayloads.set(second.id,second);
  value.carouselMutations={contains:id=>id==='first'};
  value.selectInitialLibraryItem();
  assert.equal(value.selected,second);
});

test('Initial selection reuses only a thumbnail with the exact Board metadata',async()=>{
  for(const mismatch of [{},{category_id:'other'},{trashed:true},{revision:'old'},{id:'peer'},{is_original:true}]){
    const {value,first,events}=fixture();
    first.category_id='current';
    const cached={...first,...mismatch,message:{cached:true}};
    value.thumbnailScope=value.pageScope;
    value.thumbnailPayloads=new Map([[first.id,cached]]);
    await value.selectInitialLibraryItem(()=>{});
    if(Object.keys(mismatch).length){
      assert.deepEqual(events,[]);
      assert.equal(value.selected,null);
    }else{
      assert.equal(value.selected,cached);
      assert.equal(events.length,2);
    }
  }
});

test('Initial selection discards an original thumbnail after purge or when visibility is missing',async()=>{
  for(const lifecycle of [{hidden:false,purged:true},{hidden:undefined}]){
    const {value,first,events}=fixture();
    Object.assign(first,{is_original:true,hidden:false,purged:false});
    value.thumbnailScope=value.pageScope;
    value.thumbnailPayloads=new Map([[first.id,{...first,...lifecycle,message:{cached:true}}]]);
    await value.selectInitialLibraryItem(()=>{});
    assert.deepEqual(events,[]);
    assert.equal(value.selected,null);
  }
});

test('Category activation requests one navigation and clicking it again does not reread it',async()=>{
  for(const fail of [false,true]){
    const {value,events,detail}=fixture(),category={value:''};value.library.querySelector=selector=>selector==='[data-category]'?category:detail;
    value.client.owned=true;
    value.getSelectionContinuation=()=>({begin:()=>({}),complete:()=>false});
    value.run=async(_dialog,operation)=>{try{await operation(()=>{});}catch{events.push('failed');}};
    value.items=async(_cursor,_valid,_offset,{reason})=>{events.push(reason);if(fail)throw Error('synthetic page failure');};
    await value.selectCategoryRow({id:'new-category'},{},{detail:1});
    assert.equal(category.value,'new-category');
    if(!fail)await value.selectCategoryRow({id:'new-category'},{},{detail:1});
    assert.deepEqual(events,fail?['navigation','failed']:['navigation']);
  }
});

test('Empty, unavailable and non-Graphics initial pages perform no selection reads',async()=>{
  for(const mode of ['empty','unavailable','saved','deleted','scope']){
    const {value,events}=fixture();
    if(mode==='empty')value.pageEntries=[];
    if(mode==='unavailable')value.galleryReady=false;
    if(mode==='scope')value.pageScope={...value.pageScope};
    if(['saved','deleted'].includes(mode))value.view=mode;
    await value.selectInitialLibraryItem(()=>{});
    assert.equal(value.selected,null);assert.deepEqual(events,[]);
  }
});

test('Opening Library requests initial projection only after admission and stages counts with rows',async()=>{
  const previous=globalThis.Option;globalThis.Option=class {};
  try{
    for(const failed of [false,true]){
      const {value}=fixture(),events=[];value.workspace={isConnected:true};
      value.library.querySelector=()=>({replaceChildren(){},focus(){}});
      value.show=()=>{};value.run=async(_dialog,operation)=>{try{await operation(()=>{});}catch{events.push('failed');}};
      value.admitted=async()=>events.push('admitted');value.categories=async()=>events.push('categories');
      value.items=async(_cursor,_valid,_offset,{reason})=>{events.push(reason);if(failed)throw Error('read failed');};
      await value.openLibrary();
      assert.deepEqual(events,['admitted','initial',...failed?['failed']:[]]);
    }
  }finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
});
