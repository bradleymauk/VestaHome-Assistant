import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryKeyboardTarget} from '../../custom_components/vestahome/frontend/library-panel.js';
import {recordSelection} from '../../custom_components/vestahome/frontend/record-navigation.js';

// Ownership/focus-request doubles, not native key defaults or screen-reader proof.
function fixture(view='saved') {
  const entries=['one','two','three'].map(id=>({id,revision:'1',category_id:'category',is_original:false,trashed:view==='deleted',message:{synthetic:id}})),events=[];
  const rows=entries.map((entry,index)=>({dataset:{item:entry.id},isConnected:true,disabled:false,hidden:false,setAttribute(key,value){this[key]=value;},focus(options){events.push('focus:'+entry.id);this.preventScroll=options?.preventScroll;},getBoundingClientRect(){return {top:index*40-list.scrollTop,bottom:(index+1)*40-list.scrollTop,height:40};}}));
  const list={contains:row=>rows.includes(row),clientTop:0,clientHeight:80,scrollTop:0,getBoundingClientRect:()=>({top:0})};
  const detail={replaceChildren(){}},library={open:true,querySelector:key=>key==='[data-items]'?list:detail,querySelectorAll:()=>rows};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{library,workspace:{isConnected:true},view,pageEntries:entries,pageScope:{generation:'9',category_id:null,users_only:view==='saved'},categoryPage:{generation:'9'},savedSelection:new Set(),deletedSelection:new Set(),epoch:1,librarySession:1,undo:[],
    client:{catalog:true,unresolved:false,get:async id=>{events.push('get:'+id);return entries.find(entry=>entry.id===id);},page:async(op,args)=>{events.push({op,args});return {generation:'9'};}}});
  value.buttons=value.closeInlineSaved=value.drawGraphicColors=()=>{};value.board=()=>events.push('preview');value.run=async(_dialog,operation)=>operation(()=>{});
  rows.forEach(row=>{row.matches=()=>false;row.closest=selector=>selector==='[data-item]'?row:null;});
  const event=(key,index=0,modifiers={})=>({key,target:rows[index],...modifiers,preventDefault(){this.defaultPrevented=true;},stopPropagation(){this.stopped=true;}});
  return {value,rows,entries,events,event,list};
}

test('Keyboard targets clamp to the current metadata page and reject unrelated keys/identities',()=>{
  const entries=['one','two','three'].map(id=>({id}));
  for(const [identity,key,target] of [['one','ArrowUp','one'],['three','ArrowDown','three'],['two','Home','one'],['two','End','three'],['two','ArrowUp','one'],['two','ArrowDown','three'],['two',' ','two'],['two','Delete',null],['off-page','End',null]])assert.equal(libraryKeyboardTarget(entries,identity,key),target);
  assert.equal(libraryKeyboardTarget([],'one','Home'),null);
  assert.equal(libraryKeyboardTarget(entries,null,'ArrowDown'),'one');assert.equal(libraryKeyboardTarget(entries,null,'ArrowUp'),'three');assert.equal(libraryKeyboardTarget(entries,null,' '),null);
});

test('Saved and Deleted Delete keys activate the current guarded row or bulk button only',()=>{
  for(const view of ['saved','deleted'])for(const count of [1,2]){
    const f=fixture(view);let clicks=0;const button={disabled:false,hidden:false,closest:()=>null,click(){clicks++;}};
    const frame={querySelector:()=>button};f.rows[0].closest=selector=>selector==='[data-item]'?f.rows[0]:selector==='[data-saved-row],[data-deleted-row]'?frame:null;
    const query=f.value.library.querySelector;f.value.library.querySelector=selector=>['[data-delete-selected]','[data-purge-selected]'].includes(selector)?button:query(selector);
    f.value[view==='saved'?'savedSelection':'deletedSelection']=new Set(f.entries.slice(0,count).map(row=>row.id));
    const event=f.event('Delete');f.value.handleLibraryKey(event);assert.equal(clicks,1);assert.equal(event.defaultPrevented,true);
    button.disabled=true;f.value.handleLibraryKey(f.event('Delete'));assert.equal(clicks,1);
    button.disabled=false;for(const flags of [{repeat:true},{ctrlKey:true},{shiftKey:true},{isComposing:true}])f.value.handleLibraryKey(f.event('Delete',0,flags));assert.equal(clicks,1);
  }
});

test('Saved and Deleted arrows select pointed rows; Shift extends from the focused row before an anchor exists',async()=>{
  for(const view of ['saved','deleted']){
    const {value,rows,event}=fixture(view),key=event('ArrowDown',0,{shiftKey:true});await value.handleLibraryKey(key);
    const selected=view==='saved'?value.savedSelection:value.deletedSelection;assert.deepEqual([...selected],['one','two']);assert.equal(key.defaultPrevented,true);assert.equal(key.stopped,true);assert.equal(value.focusAfterElement,rows[1]);
    await value.handleLibraryKey(event('End',1,{shiftKey:true}));assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],['one','two','three']);
    await value.handleLibraryKey(event('ArrowUp',2));assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],['two']);assert.equal(value.selected.id,'two');
  }
});

test('Control navigation moves focus only, then Control Space toggles the caret without changing another selection',async()=>{
  for(const view of ['saved','deleted']){
    const {value,event,events,list,rows}=fixture(view),selection=new Set(['one']);if(view==='saved')value.savedSelection=selection;else value.deletedSelection=selection;
    const key=event('End',0,{ctrlKey:true});await value.handleLibraryKey(key);assert.deepEqual(events,['focus:three']);assert.equal(rows[2].preventScroll,true);assert.equal(list.scrollTop,40);assert.deepEqual([...selection],['one']);assert.equal(key.defaultPrevented,true);
    events.length=0;await value.handleLibraryKey(event(' ',2,{ctrlKey:true}));assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],['one','three']);assert.ok(events.includes('get:three'));
    assert.equal(events.some(value=>value?.command),false);
  }
});

test('Control Shift range unions with prior selection, and plain Space replaces it without native duplicate activation',async()=>{
  const {value,event}=fixture();value.savedSelection=new Set(['three']);value.savedAnchor='one';
  await value.handleLibraryKey(event('ArrowDown',0,{ctrlKey:true,shiftKey:true}));assert.deepEqual([...value.savedSelection],['one','two','three']);
  const space=event(' ',1);await value.handleLibraryKey(space);assert.deepEqual([...value.savedSelection],['two']);assert.equal(space.defaultPrevented,true);
  const range=recordSelection(value.pageEntries,['off-page'],'three',{range:true,anchor:'one'});assert.deepEqual(range.identities,['one','two','three']);
});

test('Focus on the list surface can resume navigation after deletion without inventing an off-page caret',async()=>{
  const {value,event,rows}=fixture(),key=event('ArrowDown');key.target=value.library.querySelector('[data-items]');key.target.matches=()=>false;key.target.closest=()=>null;
  await value.handleLibraryKey(key);assert.deepEqual([...value.savedSelection],['one']);assert.equal(value.focusAfterElement,rows[0]);
});

test('Text IME modal busy uncertain row-action disabled hidden detached and unsupported keys are not captured',()=>{
  for(const mode of ['text','editable','ime','ime-code','handled','modal','busy','uncertain','closed','disconnected','inline','category-edit','action','disabled','hidden','detached','off-page','alt','both-control','delete','undo','enter']){
    const {value,event,rows,events}=fixture(),key=event('ArrowDown');
    if(mode==='text')key.target.matches=()=>true;if(mode==='editable')key.target.closest=()=>({});if(mode==='ime')key.isComposing=true;if(mode==='ime-code')key.keyCode=229;if(mode==='handled')key.defaultPrevented=true;if(mode==='modal')value.purge={open:true};if(mode==='busy')value.working=true;if(mode==='uncertain')value.client.unresolved=true;if(mode==='closed')value.library.open=false;if(mode==='disconnected')value.workspace.isConnected=false;if(mode==='inline')value.inlineSaved={};if(mode==='category-edit')value.inlineCategory={};if(mode==='action')key.target.closest=()=>null;if(mode==='disabled')rows[0].disabled=true;if(mode==='hidden')rows[0].hidden=true;if(mode==='detached')rows[0].isConnected=false;if(mode==='off-page')rows[0].dataset.item='other';if(mode==='alt')key.altKey=true;if(mode==='both-control'){key.ctrlKey=key.metaKey=true;}if(mode==='delete')key.key='Delete';if(mode==='undo'){key.key='z';key.ctrlKey=true;}if(mode==='page-down')key.key='PageDown';if(mode==='enter')key.key='Enter';
    value.handleLibraryKey(key);assert.deepEqual(events,[],mode);if(mode!=='handled')assert.notEqual(key.defaultPrevented,true,mode);
  }
});

test('Stale navigation cannot acquire a selection or advance focus, and held keys are not queued during a pending read',async()=>{
  for(const view of ['saved','deleted']){
    const {value,event,events}=fixture(view);value.client.page=async()=>({generation:'10'});
    await assert.rejects(value.handleLibraryKey(event('ArrowDown')),{code:'stale_generation'});assert.equal(value.focusAfterElement,undefined);assert.equal((view==='saved'?value.savedSelection:value.deletedSelection).size,0);
    events.length=0;value.working=true;value.handleLibraryKey(event('End'));assert.deepEqual(events,[]);
  }
});

function trackSavedSelection(value,rows,identities){
  value.savedSelection=new Set(identities);value.savedAnchor='one';value.selected=null;const writes=[];
  for(const row of rows){row['aria-pressed']=String(identities.includes(row.dataset.item));row.getAttribute=name=>row[name]??null;row.setAttribute=(name,state)=>{row[name]=state;if(name==='aria-pressed')writes.push([row.dataset.item,state]);};}
  return writes;
}

test('Saved Shift extension retains the verified highlights through both reads and changes only the added row',async()=>{
  const {value,rows,entries,event}=fixture(),writes=trackSavedSelection(value,rows,['one','two']);
  let releaseDetail,releasePage,pageEntered;
  const detailGate=new Promise(resolve=>{releaseDetail=resolve;}),pageGate=new Promise(resolve=>{releasePage=resolve;}),entered=new Promise(resolve=>{pageEntered=resolve;});
  value.client.get=async()=>{await detailGate;return entries[2];};value.client.page=async()=>{pageEntered();await pageGate;return {generation:'9'};};
  const extending=value.handleLibraryKey(event('ArrowDown',1,{shiftKey:true}));
  assert.deepEqual([...value.savedSelection],['one','two']);assert.deepEqual(writes,[]);assert.equal(value.savedAnchor,'one');
  releaseDetail();await entered;
  assert.deepEqual([...value.savedSelection],['one','two']);assert.deepEqual(writes,[]);
  releasePage();await extending;
  assert.deepEqual([...value.savedSelection],['one','two','three']);assert.deepEqual(writes,[['three','true']]);assert.equal(value.focusAfterElement,rows[2]);
});

test('Saved Shift contraction does not unselect and reselect rows that stay in the range',async()=>{
  const {value,rows,event}=fixture(),writes=trackSavedSelection(value,rows,['one','two','three']);
  await value.handleLibraryKey(event('ArrowUp',2,{shiftKey:true}));
  assert.deepEqual([...value.savedSelection],['one','two']);assert.deepEqual(writes,[['three','false']]);assert.equal(value.savedAnchor,'one');assert.equal(value.focusAfterElement,rows[1]);
});

test('Saved toggle to a single row stages its remaining preview before adopting the smaller selection',async()=>{
  const {value,rows,entries,event}=fixture(),writes=trackSavedSelection(value,rows,['one','two']);let release,remainingEntered;
  const gate=new Promise(resolve=>{release=resolve;}),entered=new Promise(resolve=>{remainingEntered=resolve;});
  value.client.get=async id=>{if(id==='one'){remainingEntered();await gate;}return entries.find(entry=>entry.id===id);};
  const selecting=value.handleLibraryKey(event(' ',1,{ctrlKey:true}));await entered;
  assert.deepEqual([...value.savedSelection],['one','two']);assert.equal(value.selected,null);assert.deepEqual(writes,[]);
  release();await selecting;
  assert.deepEqual([...value.savedSelection],['one']);assert.equal(value.selected,entries[0]);assert.deepEqual(writes,[['two','false']]);
});

test('Saved selection with a failed closing generation clears the invalid frame rather than adopting its range',async()=>{
  const {value,rows,event}=fixture();trackSavedSelection(value,rows,['one','two']);value.client.page=async()=>({generation:'10'});
  await assert.rejects(value.handleLibraryKey(event('ArrowDown',1,{shiftKey:true})),{code:'stale_generation'});
  assert.equal(value.savedSelection.size,0);assert.equal(value.selected,null);assert.ok(rows.every(row=>row.getAttribute('aria-pressed')==='false'));assert.equal(value.focusAfterElement,undefined);
});

test('A retired Saved selection read cannot clear or replace a newer selection',async()=>{
  const {value,rows,entries,event}=fixture();trackSavedSelection(value,rows,['one','two']);let release;
  const gate=new Promise(resolve=>{release=resolve;});value.client.get=async()=>{await gate;return entries[2];};
  const selecting=value.handleLibraryKey(event('ArrowDown',1,{shiftKey:true}));
  value.epoch++;const writes=trackSavedSelection(value,rows,['three']);value.selected=entries[2];
  release();await assert.rejects(selecting,{code:'library_session_changed'});
  assert.deepEqual([...value.savedSelection],['three']);assert.equal(value.selected,entries[2]);assert.deepEqual(writes,[]);assert.equal(value.focusAfterElement,undefined);
});

test('Deleted Shift selection also retains the prior range during verified reads',async()=>{
  const {value,rows,entries,event}=fixture('deleted');value.deletedSelection=new Set(['one','two']);value.deletedAnchor='one';const writes=[];
  for(const row of rows){row['aria-pressed']=String(value.deletedSelection.has(row.dataset.item));row.getAttribute=name=>row[name];row.setAttribute=(name,state)=>{row[name]=state;writes.push([row.dataset.item,state]);};}
  let release;const gate=new Promise(resolve=>{release=resolve;});value.client.get=async()=>{await gate;return entries[2];};
  const pending=value.handleLibraryKey(event('ArrowDown',1,{shiftKey:true}));assert.deepEqual([...value.deletedSelection],['one','two']);assert.deepEqual(writes,[]);
  release();await pending;assert.deepEqual([...value.deletedSelection],['one','two','three']);assert.deepEqual(writes,[['three','true']]);
});

test('Saved and Deleted Shift navigation gives its range anchor to the verified continuation owner',async()=>{
  for(const view of ['saved','deleted'])for(const [name,index,direction,offset]of [['ArrowDown',2,1,0],['ArrowUp',0,-1,-1],['PageDown',2,1,1]]){
    const {value,event}=fixture(view),calls=[];value.itemPrevious={before:true};value.itemNext={after:true};
    value.navigateLibraryPage=(...args)=>calls.push(args);
    const key=event(name,index,{shiftKey:true});await value.handleLibraryKey(key);
    assert.equal(key.defaultPrevented,true);assert.deepEqual(calls,[[direction,{selectionOffset:offset,modifiers:{shiftKey:true,selectionAnchor:value.pageEntries[index].id}}]],view+' '+name);
  }
});
