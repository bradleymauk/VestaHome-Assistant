import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';

function fixture() {
  const events=[],load={disabled:false},row={dataset:{item:'board'},isConnected:true,setAttribute(){}},detail={};
  const item={id:'board',revision:'1',category_id:'category',is_original:false,trashed:false,message:{bits:[[1]]}};
  const library={open:true,contains:node=>node===row,querySelector:key=>key==='[data-load]'?load:detail,querySelectorAll:()=>[row],close(){this.open=false;}};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{library,view:'graphics',epoch:1,librarySession:1,working:false,
    pageEntries:[item],pageScope:{generation:'1',category_id:null},categoryPage:{generation:'1'},selected:item,
    client:{unresolved:false,get:async()=>item,page:async()=>({generation:'1'})},workspace:{isConnected:true,values:[],edit:action=>{events.push('edit');action();},draft:{load:message=>events.push(message)}}});
  value.run=async(_dialog,action)=>{value.working=true;try{await action(()=>{if(!library.open||!value.workspace.isConnected)throw Error('obsolete');});}catch{events.push('rejected');}finally{value.working=false;value.buttons();}};
  value.buttons=()=>{load.disabled=value.working||!value.selected;};
  value.clearSelection=()=>{value.selected=null;};value.drawGraphicColors=value.board=()=>{};
  return {value,row,item,events,load,library};
}

test('Carousel double-click uses the existing revalidated Playground load, never a mutation or publish',async()=>{
  const {value,row,item,events,library}=fixture();
  await value.doubleClickSaved(row);
  assert.deepEqual(events,['edit',item.message]);assert.equal(library.open,false);assert.equal(value.loaded,true);
});

test('Preview double-click loads only the current eligible Graphics or Saved board',async()=>{
  for(const view of ['graphics','saved']){
    const {value,item,events}=fixture();value.view=view;
    await value.doubleClickBoardPreview(item);
    assert.deepEqual(events,['edit',item.message]);
  }
});

test('Preview shortcut rejects Deleted, obsolete, editing, unresolved, disconnected and disabled targets',async()=>{
  for(const block of ['deleted','obsolete','editing','unresolved','disconnected','disabled','closed','working']){
    const {value,item,events,load,library}=fixture();let owner=item;
    if(block==='deleted')value.view='deleted';if(block==='obsolete')owner={...item};
    if(block==='editing')value.inlineSaved={};if(block==='unresolved')value.client.unresolved=true;
    if(block==='disconnected')value.workspace.isConnected=false;if(block==='disabled')load.disabled=true;
    if(block==='closed')library.open=false;if(block==='working')value.working=true;
    await value.doubleClickBoardPreview(owner);assert.deepEqual(events,[],block);
  }
});

test('Double-click during the first selection read waits for that exact row before loading',async()=>{
  const {value,row,item,events}=fixture();let release;
  value.client.get=()=>new Promise(resolve=>{release=()=>{value.client.get=async()=>item;resolve(item);};});
  const selection=value.selectLibraryItem(item,row,{detail:1});
  assert.equal(value.working,true);value.doubleClickSaved(row);assert.equal(value.itemSelection.pendingLoad,true);
  assert.deepEqual(events,[]);release();await selection;
  assert.deepEqual(events,['edit',item.message]);
});

test('A queued carousel shortcut cannot survive failed reads, changed session, generation, row or tab',async()=>{
  for(const mode of ['failure','session','generation','row','tab','epoch','disconnected']){
    const {value,row,item,events}=fixture();let release;
    value.client.get=()=>new Promise((resolve,reject)=>{release=()=>mode==='failure'?reject(Error('read failed')):resolve(item);});
    const selection=value.selectLibraryItem(item,row,{detail:1});value.doubleClickSaved(row);
    if(mode==='session')value.librarySession++;if(mode==='generation')value.pageScope.generation='2';
    if(mode==='row')row.isConnected=false;if(mode==='tab')value.view='saved';if(mode==='epoch')value.epoch++;
    if(mode==='disconnected')value.workspace.isConnected=false;
    release();await selection;assert.equal(events.includes('edit'),false,mode);
  }
});

test('Carousel activation ignores detached, foreign, unadmitted and differently selected rows',async()=>{
  for(const mode of ['detached','foreign','unadmitted','other-selection','busy-other-row']){
    const {value,row,events,library}=fixture();
    if(mode==='detached')row.isConnected=false;if(mode==='foreign')library.contains=()=>false;
    if(mode==='unadmitted')value.pageEntries=[];if(mode==='other-selection')value.selected={id:'other'};
    if(mode==='busy-other-row'){value.working=true;value.itemSelection={row:{}};}
    await value.doubleClickSaved(row);assert.deepEqual(events,[],mode);assert.equal(value.itemSelection?.pendingLoad,undefined);
  }
});

test('Saved name double-click uses the primary Playground action and never opens editing',async()=>{
  const {value,row,events}=fixture();value.view='saved';value.beginSavedEdit=target=>events.push(target);
  await value.doubleClickSaved(row);assert.deepEqual(events,['edit',value.pageEntries[0].message]);assert.equal(value.library.open,false);
});

test('Shortcut revalidation rejects changed or deleted payloads without touching the draft',async()=>{
  for(const replacement of [{revision:'2'},{trashed:true}]){
    const {value,row,item,events}=fixture();value.client.get=async()=>({...item,...replacement});
    await value.doubleClickSaved(row);assert.deepEqual(events,['rejected']);
  }
});
