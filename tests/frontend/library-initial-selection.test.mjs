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
  return {value,first,rows,events,detail};
}

test('Opening selection previews the first verified board and marks its whole card',async()=>{
  const {value,first,rows,events,detail}=fixture();
  await value.selectInitialLibraryItem(()=>{});
  assert.equal(value.selected.id,first.id);
  assert.deepEqual(rows.map(row=>row['aria-pressed']),['true','false']);
  assert.deepEqual(events,['first',{host:detail,message:first.message},'colors']);
});

test('Initial selection reuses only a thumbnail with the exact Board metadata',async()=>{
  for(const mismatch of [{},{category_id:'other'},{trashed:true},{revision:'old'}]){
    const {value,first,events}=fixture();
    first.category_id='current';
    const cached={...first,...mismatch,message:{cached:true}};
    value.thumbnailScope=value.pageScope;
    value.thumbnailPayloads=new Map([[first.id,cached]]);
    await value.selectInitialLibraryItem(()=>{});
    if(Object.keys(mismatch).length){
      assert.equal(events[0],first.id);
      assert.equal(value.selected.message,first.message);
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
    assert.equal(events[0],first.id);
    assert.equal(value.selected.message,first.message);
  }
});

test('Category activation leaves a fresh page unselected and clicking it again does not reread it',async()=>{
  for(const fail of [false,true]){
    const {value,events,detail}=fixture(),category={value:''};value.library.querySelector=selector=>selector==='[data-category]'?category:detail;
    value.getSelectionContinuation=()=>({begin:()=>({}),complete:()=>false});
    value.run=async(_dialog,operation)=>{try{await operation(()=>{});}catch{events.push('failed');}};
    value.items=async()=>{events.push('items');if(fail)throw Error('synthetic page failure');};
    await value.selectCategoryRow({id:'new-category'},{},{detail:1});
    assert.equal(category.value,'new-category');assert.equal(value.selected,null);
    if(!fail)await value.selectCategoryRow({id:'new-category'},{},{detail:1});
    assert.deepEqual(events,fail?['items','failed']:['items']);
  }
});

test('Empty, unavailable and non-Graphics initial pages perform no selection reads',async()=>{
  for(const mode of ['empty','unavailable','saved','deleted']){
    const {value,events}=fixture();
    if(mode==='empty')value.pageEntries=[];
    if(mode==='unavailable')value.galleryReady=false;
    if(['saved','deleted'].includes(mode))value.view=mode;
    await value.selectInitialLibraryItem(()=>{});
    assert.equal(value.selected,null);assert.deepEqual(events,[]);
  }
});

test('Obsolete initial detail, generation or dialog admission never selects a board',async()=>{
  for(const mode of ['revision','deleted','identity','original','generation','closed','session','scope','view']){
    const {value,first,rows}=fixture();let valid=()=>{};
    value.client.get=async()=>{
      if(mode==='session')value.librarySession++;
      if(mode==='scope')value.pageScope={...value.pageScope};
      if(mode==='view')value.view='saved';
      return {...first,...(mode==='revision'?{revision:'2'}:mode==='deleted'?{trashed:true}:mode==='identity'?{id:'other'}:mode==='original'?{is_original:true}: {})};
    };
    if(mode==='generation')value.client.page=async()=>({generation:'8'});
    if(mode==='closed')valid=()=>{throw Error('closed');};
    await assert.rejects(value.selectInitialLibraryItem(valid));
    assert.equal(value.selected,null,mode);assert.ok(rows.every(row=>row['aria-pressed']===undefined),mode);
  }
});

test('Opening Library selects only after admission, categories and items succeed',async()=>{
  const previous=globalThis.Option;globalThis.Option=class {};
  try{
    for(const failed of [false,true]){
      const {value}=fixture(),events=[];
      value.library.querySelector=()=>({replaceChildren(){},focus(){}});
      value.show=()=>{};value.run=async(_dialog,operation)=>{try{await operation(()=>{});}catch{events.push('failed');}};
      value.admitted=async()=>events.push('admitted');value.categories=async()=>events.push('categories');
      value.items=async()=>{events.push('items');if(failed)throw Error('read failed');};
      value.selectInitialLibraryItem=async()=>events.push('select');
      await value.openLibrary();
      assert.deepEqual(events,['admitted','categories','items',failed?'failed':'select']);
    }
  }finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
});
