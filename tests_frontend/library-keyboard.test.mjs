import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryKeyboardTarget,libraryDeletedSelection} from '../custom_components/vestahome/frontend/library-panel.js';

// Ownership/focus-request doubles, not native key defaults or screen-reader proof.
function fixture(view='saved') {
  const entries=['one','two','three'].map(id=>({id,revision:'1',category_id:'category',is_original:false,trashed:view==='deleted',message:{synthetic:id}})),events=[];
  const rows=entries.map(entry=>({dataset:{item:entry.id},isConnected:true,disabled:false,hidden:false,setAttribute(key,value){this[key]=value;},focus(){events.push('focus:'+entry.id);},scrollIntoView(){events.push('scroll:'+entry.id);}}));
  const list={contains:row=>rows.includes(row)},detail={replaceChildren(){}},library={open:true,querySelector:key=>key==='[data-items]'?list:detail,querySelectorAll:()=>rows};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{library,workspace:{isConnected:true},view,pageEntries:entries,pageScope:{generation:'9',category_id:null,users_only:view==='saved'},categoryPage:{generation:'9'},savedSelection:new Set(),deletedSelection:new Set(),epoch:1,librarySession:1,undo:[],
    client:{catalog:true,unresolved:false,get:async id=>{events.push('get:'+id);return entries.find(entry=>entry.id===id);},page:async(op,args)=>{events.push({op,args});return {generation:'9'};}}});
  value.buttons=value.closeInlineSaved=value.drawGraphicColors=()=>{};value.board=()=>events.push('preview');value.run=async(_dialog,operation)=>operation(()=>{});
  rows.forEach(row=>{row.matches=()=>false;row.closest=selector=>selector==='[data-item]'?row:null;});
  const event=(key,index=0,modifiers={})=>({key,target:rows[index],...modifiers,preventDefault(){this.defaultPrevented=true;},stopPropagation(){this.stopped=true;}});
  return {value,rows,entries,events,event};
}

test('Keyboard targets clamp to the current metadata page and reject unrelated keys/identities',()=>{
  const entries=['one','two','three'].map(id=>({id}));
  for(const [identity,key,target] of [['one','ArrowUp','one'],['three','ArrowDown','three'],['two','Home','one'],['two','End','three'],['two','ArrowUp','one'],['two','ArrowDown','three'],['two',' ','two'],['two','Delete',null],['off-page','End',null]])assert.equal(libraryKeyboardTarget(entries,identity,key),target);
  assert.equal(libraryKeyboardTarget([],'one','Home'),null);
  assert.equal(libraryKeyboardTarget(entries,null,'ArrowDown'),'one');assert.equal(libraryKeyboardTarget(entries,null,'ArrowUp'),'three');assert.equal(libraryKeyboardTarget(entries,null,' '),null);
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
    const {value,event,events}=fixture(view),selection=new Set(['one']);if(view==='saved')value.savedSelection=selection;else value.deletedSelection=selection;
    const key=event('End',0,{ctrlKey:true});await value.handleLibraryKey(key);assert.deepEqual(events,['focus:three','scroll:three']);assert.deepEqual([...selection],['one']);assert.equal(key.defaultPrevented,true);
    events.length=0;await value.handleLibraryKey(event(' ',2,{ctrlKey:true}));assert.deepEqual([...(view==='saved'?value.savedSelection:value.deletedSelection)],['one','three']);assert.ok(events.includes('get:three'));
    assert.equal(events.some(value=>value?.command),false);
  }
});

test('Control Shift range unions with prior selection, and plain Space replaces it without native duplicate activation',async()=>{
  const {value,event}=fixture();value.savedSelection=new Set(['three']);value.savedAnchor='one';
  await value.handleLibraryKey(event('ArrowDown',0,{ctrlKey:true,shiftKey:true}));assert.deepEqual([...value.savedSelection],['one','two','three']);
  const space=event(' ',1);await value.handleLibraryKey(space);assert.deepEqual([...value.savedSelection],['two']);assert.equal(space.defaultPrevented,true);
  const range=libraryDeletedSelection(value.pageEntries,['off-page'],'three',{range:true,anchor:'one'});assert.deepEqual(range.identities,['one','two','three']);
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
