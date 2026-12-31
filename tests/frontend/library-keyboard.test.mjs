import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryKeyboardTarget} from '../../custom_components/vestahome/frontend/library-panel.js';
import {recordSelection} from '../../custom_components/vestahome/frontend/record-navigation.js';

// Ownership/focus-request doubles, not native key defaults or screen-reader proof.
function fixture(view='saved') {
  const entries=['one','two','three'].map(id=>({id,revision:'1',category_id:'category',is_original:false,trashed:view==='deleted',message:{synthetic:id}})),events=[];
  const rows=entries.map((entry,index)=>({dataset:{item:entry.id},isConnected:true,disabled:false,hidden:false,getAttribute(key){return this[key];},setAttribute(key,value){this[key]=value;},focus(options){this.focused=true;events.push('focus:'+entry.id);this.preventScroll=options?.preventScroll;},getBoundingClientRect(){return {top:index*40-list.scrollTop,bottom:(index+1)*40-list.scrollTop,height:40};}}));
  const list={contains:row=>rows.includes(row),clientTop:0,clientHeight:80,scrollTop:0,getBoundingClientRect:()=>({top:0})};
  const detail={replaceChildren(){}},library={open:true,dataset:{},querySelector:key=>key==='[data-items]'?list:detail,querySelectorAll:()=>rows};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{library,workspace:{isConnected:true},view,pageEntries:entries,pageScope:{authority:{collection:'library',policy_revision:'1'},generation:'9',category_id:null,users_only:view==='saved'},categoryPage:{generation:'9'},savedSelection:new Set(),deletedSelection:new Set(),epoch:1,librarySession:1,undo:[],
    client:{owned:true,ownedPolicy:async()=>({collection:'library',policy_revision:'1',generation:'9'}),catalog:true,unresolved:false,get:async id=>{events.push('get:'+id);return entries.find(entry=>entry.id===id);},page:async(op,args)=>{events.push({op,args});return {generation:'9'};}}});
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
    const selected=view==='saved'?value.savedSelection:value.deletedSelection;assert.deepEqual([...selected],['one','two']);assert.equal(key.defaultPrevented,true);assert.equal(key.stopped,true);assert.equal(rows[1].focused,true);
    await value.handleLibraryKey(event('End',1,{shiftKey:true}));assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],['one','two','three']);
    await value.handleLibraryKey(event('ArrowUp',2));assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],['two']);assert.equal(value.selected.id,'two');
  }
});

test('Control navigation moves focus only, then Control Space toggles the caret without changing another selection',async()=>{
  for(const view of ['saved','deleted']){
    const {value,event,events,list,rows}=fixture(view),selection=new Set(['one']);if(view==='saved')value.savedSelection=selection;else value.deletedSelection=selection;
    const key=event('End',0,{ctrlKey:true});await value.handleLibraryKey(key);assert.deepEqual(events,['focus:three']);assert.equal(rows[2].preventScroll,true);assert.equal(list.scrollTop,40);assert.deepEqual([...selection],['one']);assert.equal(key.defaultPrevented,true);
    events.length=0;await value.handleLibraryKey(event(' ',2,{ctrlKey:true}));assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],['one','three']);assert.deepEqual(events,['focus:three']);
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
  await value.handleLibraryKey(key);assert.deepEqual([...value.savedSelection],['one']);assert.equal(rows[0].focused,true);
});

test('Text IME modal busy uncertain row-action disabled hidden detached and unsupported keys are not captured',()=>{
  for(const mode of ['text','editable','ime','ime-code','handled','modal','busy','uncertain','closed','disconnected','inline','category-edit','action','disabled','hidden','detached','off-page','alt','both-control','delete','undo','enter']){
    const {value,event,rows,events}=fixture(),key=event('ArrowDown');
    if(mode==='text')key.target.matches=()=>true;if(mode==='editable')key.target.closest=()=>({});if(mode==='ime')key.isComposing=true;if(mode==='ime-code')key.keyCode=229;if(mode==='handled')key.defaultPrevented=true;if(mode==='modal')value.purge={open:true};if(mode==='busy')value.working=true;if(mode==='uncertain')value.client.unresolved=true;if(mode==='closed')value.library.open=false;if(mode==='disconnected')value.workspace.isConnected=false;if(mode==='inline')value.inlineSaved={};if(mode==='category-edit')value.inlineCategory={};if(mode==='action')key.target.closest=()=>null;if(mode==='disabled')rows[0].disabled=true;if(mode==='hidden')rows[0].hidden=true;if(mode==='detached')rows[0].isConnected=false;if(mode==='off-page')rows[0].dataset.item='other';if(mode==='alt')key.altKey=true;if(mode==='both-control'){key.ctrlKey=key.metaKey=true;}if(mode==='delete')key.key='Delete';if(mode==='undo'){key.key='z';key.ctrlKey=true;}if(mode==='page-down')key.key='PageDown';if(mode==='enter')key.key='Enter';
    value.handleLibraryKey(key);assert.deepEqual(events,[],mode);if(mode!=='handled')assert.notEqual(key.defaultPrevented,true,mode);
  }
});

function trackSavedSelection(value,rows,identities){
  value.savedSelection=new Set(identities);value.savedAnchor='one';value.selected=null;const writes=[];
  for(const row of rows){row['aria-pressed']=String(identities.includes(row.dataset.item));row.getAttribute=name=>row[name]??null;row.setAttribute=(name,state)=>{row[name]=state;if(name==='aria-pressed')writes.push([row.dataset.item,state]);};}
  return writes;
}

for(const view of ['saved','deleted'])test(view+' ranges change only affected highlights and never read unneeded frames',async()=>{
  const {value,rows,event}=fixture(view),key=view+'Selection';
  const writes=trackSavedSelection(value,rows,['one','two']);
  value[key]=new Set(['one','two']);value[view+'Anchor']='one';
  value.client.get=()=>assert.fail('A range has no preview');
  await value.handleLibraryKey(event('ArrowDown',1,{shiftKey:true}));
  assert.deepEqual([...value[key]],['one','two','three']);assert.deepEqual(writes,[['three','true']]);
  await value.handleLibraryKey(event('ArrowUp',2,{shiftKey:true}));
  assert.deepEqual([...value[key]],['one','two']);assert.deepEqual(writes,[['three','true'],['three','false']]);
  assert.equal(rows[1].focused,true);assert.equal(value.selected,null);
});

test('A toggled range adopts only the remaining verified preview and drops late retired reads',async()=>{
  for(const mode of ['current','stale','retired']){
    const {value,rows,entries,event}=fixture(),writes=trackSavedSelection(value,rows,['one','two']);
    const gate=Promise.withResolvers(),entered=Promise.withResolvers();
    value.client.get=async id=>{assert.equal(id,'one');entered.resolve();await gate.promise;return entries[0];};
    let refreshes=0;value.refreshOwnedLibrary=async()=>{refreshes++;};
    const selecting=value.handleLibraryKey(event(' ',1,{ctrlKey:true}));await entered.promise;
    assert.deepEqual([...value.savedSelection],['one']);assert.equal(value.selected,null);assert.deepEqual(writes,[['two','false']]);
    if(mode==='stale')value.client.ownedPolicy=async()=>({...value.pageScope.authority,generation:'10'});
    if(mode==='retired'){value.epoch++;value.savedSelection=new Set(['three']);value.selected=entries[2];}
    gate.resolve();await selecting;
    assert.equal(value.selected,mode==='retired'?entries[2]:mode==='current'?entries[0]:null);
    assert.equal(refreshes,mode==='stale'?1:0);
  }
});


test('Saved and Deleted Shift navigation gives its range anchor to the verified continuation owner',async()=>{
  for(const view of ['saved','deleted'])for(const [name,index,direction,offset]of [['ArrowDown',2,1,0],['ArrowUp',0,-1,-1],['PageDown',2,1,1]]){
    const {value,event}=fixture(view),calls=[];value.itemPrevious={before:true};value.itemNext={after:true};
    value.navigateLibraryPage=(...args)=>calls.push(args);
    const key=event(name,index,{shiftKey:true});await value.handleLibraryKey(key);
    assert.equal(key.defaultPrevented,true);assert.deepEqual(calls,[[direction,{selectionOffset:offset,modifiers:{shiftKey:true,selectionAnchor:value.pageEntries[index].id}}]],view+' '+name);
  }
});
