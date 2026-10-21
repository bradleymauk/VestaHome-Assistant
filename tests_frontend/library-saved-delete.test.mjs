import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryDeletedSelection} from '../custom_components/vestahome/frontend/library-panel.js';

// Ownership/routing doubles only; native multi-click and focus remain pending.
function fixture() {
  const value=Object.create(LibraryPanel.prototype),nodes=new Map(),rows=[],events=[];
  const control=key=>{if(!nodes.has(key))nodes.set(key,{textContent:'',replaceChildren(...children){this.children=children;},focus(){events.push('cancel-focus');}});return nodes.get(key);};
  const library={open:true,querySelector:control,querySelectorAll:()=>rows},purge={open:true,querySelector:control,setAttribute(){},close(){events.push('close');this.open=false;}};
  const entries=['one','two','three'].map(id=>({id,name:'Board '+id,revision:'1',trashed:false,is_original:false,category_id:'saved',message:{synthetic:id}}));
  for(const entry of entries)rows.push({dataset:{item:entry.id},setAttribute(key,value){this[key]=value;}});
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
  let selection=libraryDeletedSelection(entries,[],'b');
  selection=libraryDeletedSelection(entries,selection.identities,'d',{range:true,anchor:selection.anchor});assert.deepEqual(selection.identities,['b','c','d']);
  selection=libraryDeletedSelection(entries,selection.identities,'c',{toggle:true});assert.deepEqual(selection.identities,['b','d']);
  selection=libraryDeletedSelection(entries,['off-page',...selection.identities],'a',{toggle:true});assert.deepEqual(selection.identities,['a','b','d']);
  const {value}=fixture();value.clearSelection();assert.equal(value.savedSelection.size,0);assert.equal(value.savedAnchor,null);assert.equal(value.selected,null);
});

test('Saved selection validates projected generation, supports toggling, and disables single-item ownership',async()=>{
  const {value,rows,entries,events}=fixture();value.savedSelection=new Set(['one']);value.savedAnchor='one';
  await value.selectLibraryItem(entries[1],rows[1],{ctrlKey:true,detail:1});assert.deepEqual([...value.savedSelection],['one','two']);assert.equal(value.selected,null);assert.equal(rows[0]['aria-pressed'],'true');assert.equal(rows[1]['aria-pressed'],'true');
  assert.deepEqual(events[0],{op:'page_items',args:{category_id:null,trashed:false,users_only:true,limit:1}});
  await value.selectLibraryItem(entries[1],rows[1],{ctrlKey:true,detail:1});assert.equal(value.selected.id,'one');assert.equal(value.focusAfterElement,rows[1]);
  value.client.page=async()=>({generation:'9'});await assert.rejects(value.selectLibraryItem(entries[2],rows[2],{detail:1}),{code:'stale_generation'});assert.equal(value.savedSelection.size,0);assert.equal(value.selected,null);
});

test('Deleted Ctrl-toggle back to one board revalidates the remaining board for inline preview',async()=>{
  const {value,entries}=fixture();value.view='deleted';for(const entry of entries)entry.trashed=true;value.deletedSelection=new Set(['one','two']);value.deletedAnchor='one';
  await value.selectDeletedItem(entries[1],{ctrlKey:true});assert.deepEqual([...value.deletedSelection],['one']);assert.equal(value.selected.id,'one');
  value.deletedSelection=new Set(['one','two']);value.client.get=async id=>({...entries.find(entry=>entry.id===id),revision:id==='one'?'changed':'1'});
  await assert.rejects(value.selectDeletedItem(entries[1],{ctrlKey:true}),{code:'stale_revision'});assert.equal(value.selected,null);
});

test('Named Cancel-first review captures immutable exact IDs without mutation or payload reads',()=>documentRows(async()=>{
  const {value,nodes,events,entries}=fixture();value.client.get=()=>assert.fail('Review is metadata-only');
  await value.openSavedDeletion();assert.deepEqual(value.bulkCapture.entries.map(entry=>entry.id),['one','two']);assert.equal(value.bulkCapture.command,'delete_selected');assert.equal(value.purgeMode,'delete-selected');
  assert.deepEqual(nodes.get('[data-recovery-items]').children.map(row=>row.textContent),['Board one','Board two']);assert.match(nodes.get('p').textContent,/Deleted/);assert.equal(events.at(-1),'cancel-focus');assert.equal(events.some(event=>event.command),false);
  entries[0].name='Newer name';value.savedSelection=new Set(['three']);assert.equal(value.bulkCapture.entries[0].name,'Board one');assert.ok(Object.isFrozen(value.bulkCapture.entries[0]));
  await value.deleteBulkSelection();assert.deepEqual(events.find(event=>event.command),{command:'delete_selected',args:{identities:['one','two'],generation:'8'}});assert.match(nodes.get('[data-status]').textContent,/Moved 2 saved boards to Deleted/);assert.equal(value.undo.length,0);assert.equal(value.bulkCapture,null);
}));

test('Off-page, original, stale-generation and unresolved captures cannot acquire deletion consent',()=>documentRows(async()=>{
  for(const mode of ['offpage','original','generation','unresolved','wrong-view']){
    const {value,events}=fixture();if(mode==='offpage')value.savedSelection.add('offpage');if(mode==='original')value.pageEntries[0].is_original=true;if(mode==='generation')value.client.page=async()=>({generation:'9'});if(mode==='unresolved')value.client.unresolved=true;if(mode==='wrong-view')value.view='graphics';
    if(['unresolved','wrong-view'].includes(mode))await value.openSavedDeletion();else await assert.rejects(value.openSavedDeletion(),{code:mode==='generation'?'stale_generation':'invalid_saved_selection'});
    assert.equal(value.bulkCapture,undefined);assert.equal(events.includes('show'),false);assert.equal(events.some(event=>event.command),false);
  }
}));

test('Committed batch refresh failure and recovered receipt never resubmit deletion',async()=>{
  const {value,nodes,events}=fixture();value.categories=async()=>{throw {code:'library_unavailable'};};
  await value.finishBulkDeletion({affected:'2'},()=>{});assert.match(nodes.get('[data-status]').textContent,/Moved 2/);assert.match(nodes.get('[data-error]').textContent,/committed.*do not repeat/);assert.equal(value.savedSelection.size,0);
  value.client.pending={descriptor:{command:'delete_selected'}};value.recordResult=()=>{};await value.confirmRecovered(value.purge,{affected:'2'},()=>{});assert.equal(events.some(event=>event.command),false);assert.equal(value.bulkCapture,null);assert.equal(events.at(-1),'close');
});
