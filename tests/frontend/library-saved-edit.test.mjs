import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

// Small ownership doubles, not native DOM, focus, select-picker or IME proof.
function node() {
  return {children:[],dataset:{},isConnected:true,disabled:false,hidden:false,open:true,focused:0,
    append(child){this.children.push(child);child.parentElement=this;},
    insertBefore(child){this.append(child);},replaceChildren(...children){this.children=children;},
    remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(child=>child!==this);this.parentElement=null;},focus(){this.focused++;},setAttribute(){},removeAttribute(){},
    contains(child){return this===child||this.children.some(node=>node.contains?.(child));}};
}
function fixture() {
  const value=Object.create(LibraryPanel.prototype),library=node(),row=node(),status={textContent:''},error={textContent:''},controls=new Map();
  const host=node();host.append(row);library.append(host);row.closest=selector=>selector==='[data-saved-row]'?host:null;
  row.dataset.item='user';library.querySelector=key=>key==='[data-status]'?status:key==='[data-error]'?error:row;library.querySelectorAll=()=>[row];
  const item={id:'user',revision:'3',name:'Before',category_id:'category',is_original:false,trashed:false,message:{synthetic:true}},events=[];
  Object.assign(value,{library,workspace:{isConnected:true},view:'saved',epoch:1,librarySession:2,savedId:'saved',working:false,railReady:true,pageScope:{generation:'9',category_id:null},categoryPage:{generation:'9'},pageEntries:[item],selected:item,
    client:{unresolved:false,get:async(_id,op)=>op==='get_category'?{id:'category',name:'Birthday',revision:'1'}:item,page:async()=>({generation:'9'})}});
  value.run=async(_dialog,operation)=>operation(()=>{});value.closeInlineCategory=value.clearDrag=value.buttons=value.drawGraphicColors=value.board=()=>{};
  value.names={normalize:name=>{if(!name.trim())throw {code:'invalid_library_name'};return name.trim();}};
  value.categories=async element=>{element.categoryNext={position:'0'};};value.items=async()=>{};
  value.mutation=async(command,args)=>{events.push({command,args});return {references:[{id:'user',revision:'4'}]};};
  value.createSavedEditor=(detail,source)=>{
    const element=node(),input=Object.assign(node(),{value:detail.name,isConnected:true,disabled:false,select(){this.selected=true;}}),select={value:detail.category_id,replaceChildren(){}},save={};
    controls.set('[data-inline-cancel]',{});
    element.querySelector=key=>controls.get(key);
    return {element,input,select,save,row:source,identity:detail.id,revision:detail.revision,generation:'9',epoch:1,session:2};
  };
  return {value,library,row,item,events,status,error,controls};
}
async function options(operation) {
  const previous=globalThis.Option;globalThis.Option=class {constructor(text,value){this.text=text;this.value=value;}};
  try{await operation();}finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
}

test('Saved row edit captures its exact identity/revision, reads bounded categories and never mutates on opening',()=>options(async()=>{
  const {value,row,events}=fixture();await value.beginSavedEdit(row);const edit=value.inlineSaved;
  assert.equal(edit.element.parentElement,row.parentElement);assert.equal(edit.input.value,'Before');assert.equal(edit.select.value,'category');assert.equal(edit.revision,'3');assert.equal(value.focusAfterElement,edit.input);assert.deepEqual(events,[]);
  edit.input.value=' After ';edit.select.value='destination';await value.saveInlineSaved();
  assert.deepEqual(events,[{command:'edit',args:{identity:'user',revision:'3',name:'After',category_id:'destination'}}]);assert.equal(value.inlineSaved,null);assert.equal(row.hidden,false);
}));

test('Escape cancels the complete inline draft, restores its row focus and does not mutate',()=>options(async()=>{
  const {value,row,events}=fixture();await value.beginSavedEdit(row);const edit=value.inlineSaved;edit.input.value='Not saved';edit.select.value='destination';let prevented=false;
  edit.element.onkeydown({key:'Escape',preventDefault(){prevented=true;},stopPropagation(){}});
  assert.equal(prevented,true);assert.equal(value.inlineSaved,null);assert.equal(row.hidden,false);assert.equal(row.focused,1);assert.deepEqual(events,[]);
}));

test('Enter saves one current Saved board edit, but repeat, IME, busy and disabled handlers cannot submit',()=>options(async()=>{
  const {value,row,events}=fixture();await value.beginSavedEdit(row);const edit=value.inlineSaved;edit.input.value='Enter saved';
  const key=extra=>({key:'Enter',target:edit.input,preventDefault(){},stopPropagation(){},...extra});
  for(const extra of [{repeat:true},{isComposing:true},{keyCode:229},{ctrlKey:true}])await edit.element.onkeydown(key(extra));
  value.working=true;await edit.element.onkeydown(key());value.working=false;edit.save.disabled=true;await edit.element.onkeydown(key());assert.equal(events.length,0);
  edit.save.disabled=false;await edit.element.onkeydown(key());assert.equal(events.length,1);assert.equal(value.inlineSaved,null);
  await edit.element.onkeydown(key());assert.equal(events.length,1);
}));

test('Duplicate/invalid names retain both draft fields; busy or uncertain edits cannot start another mutation',()=>options(async()=>{
  const {value,row,events}=fixture();await value.beginSavedEdit(row);const edit=value.inlineSaved;edit.input.value=' ';edit.select.value='destination';
  await assert.rejects(value.saveInlineSaved(),{code:'invalid_library_name'});assert.equal(value.inlineSaved,edit);assert.deepEqual(events,[]);
  edit.input.value='Taken';value.mutation=async()=>{throw {code:'duplicate_name'};};await assert.rejects(value.saveInlineSaved(),{code:'duplicate_name'});assert.equal(edit.input.value,'Taken');assert.equal(edit.select.value,'destination');assert.equal(edit.element.parentElement,row.parentElement);
  value.mutation=()=>assert.fail('No second action');value.client.unresolved=true;await value.saveInlineSaved();value.client.unresolved=false;value.working=true;await value.saveInlineSaved();
  edit.element.onkeydown({key:'Escape',preventDefault(){},stopPropagation(){}});assert.equal(value.inlineSaved,edit);
}));

test('An uncertain board edit retires its draft without resending when the original is recovered',()=>options(async()=>{
  const {value,row}=fixture();await value.beginSavedEdit(row);value.inlineSaved.input.value='Submitted name';let writes=0;
  value.mutation=async()=>{writes++;value.client.unresolved=true;throw {code:'owned_uncertain'};};
  await assert.rejects(value.saveInlineSaved(),{code:'owned_uncertain'});assert.equal(value.inlineSaved,null);assert.equal(row.hidden,false);
  value.client.unresolved=false;await value.saveInlineSaved();assert.equal(writes,1);
}));

test('An inline duplicate marks the row and name without a message, and clears on correction',()=>options(async()=>{
  const {value,row,error}=fixture();await value.beginSavedEdit(row);const edit=value.inlineSaved;
  edit.input.value='Taken';edit.select.value='destination';value.run=LibraryPanel.prototype.run;
  value.mutation=async()=>{throw {code:'duplicate_name'};};await value.saveInlineSaved();
  assert.equal(error.textContent,'');assert.equal(edit.element.dataset.invalid,'true');assert.equal(edit.duplicate,true);
  assert.equal(value.inlineSaved,edit);assert.equal(edit.select.value,'destination');
  edit.input.value='Corrected';edit.input.oninput();assert.equal(edit.element.dataset.invalid,undefined);assert.equal(edit.duplicate,false);
}));

test('Originals and obsolete generation/session/row contexts never acquire a mutable saved editor',()=>options(async()=>{
  for(const mode of ['original','generation','session','detached']){
    const {value,row,item,events}=fixture();
    if(mode==='original')item.is_original=true;
    if(mode==='generation')value.client.page=async()=>({generation:'10'});
    if(mode==='session')value.client.get=async()=>{value.librarySession++;return item;};
    if(mode==='detached')row.isConnected=false;
    if(mode==='original')await value.beginSavedEdit(row);else await assert.rejects(value.beginSavedEdit(row),{code:mode==='generation'?'stale_generation':'library_session_changed'});
    assert.equal(value.inlineSaved,undefined);assert.notEqual(row.hidden,true);assert.deepEqual(events,[]);
  }
}));

test('Category paging that detects a changed generation fences Save until the draft is closed',()=>options(async()=>{
  const {value,row,events}=fixture();await value.beginSavedEdit(row);const edit=value.inlineSaved;edit.input.value='After';edit.select.value='destination';
  value.client.page=async()=>({generation:'10'});
  await assert.rejects(value.inlineSavedCategories(edit,null,()=>{}),{code:'stale_generation'});assert.equal(edit.stale,true);
  await assert.rejects(value.saveInlineSaved(),{code:'stale_generation'});assert.deepEqual(events,[]);assert.equal(edit.input.value,'After');
}));


test('Retired saved editor callbacks cannot save or cancel a replacement draft',()=>options(async()=>{
  const {value,row,events,controls}=fixture();await value.beginSavedEdit(row);const old=value.inlineSaved;
  const cancel=controls.get('[data-inline-cancel]').onclick;
  await value.beginSavedEdit(row);const current=value.inlineSaved;current.input.value='Retained replacement';
  old.save.onclick();cancel();old.element.onkeydown({key:'Escape',preventDefault(){},stopPropagation(){}});
  assert.equal(value.inlineSaved,current);assert.equal(current.input.value,'Retained replacement');assert.equal(current.element.parentElement,row.parentElement);
  assert.equal(old.input.value,'');assert.equal(old.select.value,'');assert.deepEqual(events,[]);
}));

test('Opening Add from a saved category keeps the current row draft and epoch instead of closing the editor',()=>options(async()=>{
  const {value,row}=fixture();await value.beginSavedEdit(row);const editing=value.inlineSaved;editing.input.value='Unsaved rename';editing.select.value='chosen';
  const input={},error={},status={};value.categoryCreate={open:false,querySelector:key=>key==='[data-category-name]'?input:key==='[data-error]'?error:status,showModal(){this.open=true;}};input.focus=()=>{};value.cancelLibraryHover=()=>{};
  value.show=()=>assert.fail('Generic modal opening must not discard the saved edit');const epoch=value.epoch;value.openSavedCategoryCreation(editing);
  assert.equal(value.inlineSaved,editing);assert.equal(value.categoryEditing,editing);assert.equal(editing.input.value,'Unsaved rename');assert.equal(editing.select.value,'chosen');assert.equal(value.epoch,epoch);assert.equal(value.categoryCreate.open,true);
}));

test('Created category changes only the retained edit destination, not the board name or saved content',()=>options(async()=>{
  const {value,row,item,events}=fixture();await value.beginSavedEdit(row);const editing=value.inlineSaved;editing.input.value='Unsaved rename';value.categoryEditing=editing;value.categoryParent=value.library;
  const category={id:'new-category',name:'New category'};value.client.get=async(id,op)=>op==='get_category'?category:item;value.client.page=async()=>({generation:'10'});
  value.categoryCreate={close(){value.epoch++;editing.epoch=value.epoch;value.categoryEditing=null;}};
  await value.finishCategoryCreation({generation:'10',references:[{id:category.id}]},()=>{});
  assert.equal(editing.select.value,category.id);assert.equal(editing.generation,'10');assert.equal(editing.input.value,'Unsaved rename');assert.equal(item.name,'Before');assert.equal(item.category_id,'category');assert.deepEqual(events,[]);
}));

test('An unrelated edit during category creation cannot rebase the retained board draft',()=>options(async()=>{
  const {value,row,item}=fixture();await value.beginSavedEdit(row);const editing=value.inlineSaved;value.categoryEditing=editing;value.categoryParent=value.library;
  value.client.get=async(id,op)=>op==='get_category'?{id:'new',name:'New'}:{...item,revision:'4'};
  await assert.rejects(value.finishCategoryCreation({generation:'10',references:[{id:'new'}]},()=>{}),{code:'stale_revision'});assert.equal(value.inlineSaved,editing);assert.equal(editing.input.value,'Before');
}));

test('Verified Saved editing stays silent while refreshing and after restoring row focus',async()=>{
  const {value,row,status,error,events}=fixture();let release;
  const waiting=new Promise(resolve=>{release=resolve;});
  value.categories=async()=>{await waiting;};
  const refreshing=value.finishSavedEdit({references:[{id:'user',revision:'4'}]},()=>{});
  assert.equal(status.textContent,'');assert.equal(error.textContent,'');
  release();await refreshing;
  assert.equal(status.textContent,'');assert.equal(error.textContent,'');assert.equal(value.focusAfterElement,row);assert.deepEqual(events,[]);
});

test('Recovered Saved editing refreshes silently without resending its original',async()=>{
  const {value,status,error,events}=fixture();
  value.client.pending={descriptor:{command:'edit'}};value.recordResult=(_command,result)=>events.push(result);
  const result={references:[{id:'user',revision:'4'}]};
  await value.confirmRecovered(value.library,result,()=>{});
  assert.deepEqual(events,[result]);assert.equal(status.textContent,'');assert.equal(error.textContent,'');
});

test('A committed edit refresh failure reports committed state, not a new Save, and receipt recovery is refresh-only',async()=>{
  const {value,status,error,events}=fixture();value.categories=async()=>{throw {code:'library_unavailable'};};
  await value.finishSavedEdit({references:[{id:'user',revision:'4'}]},()=>{});assert.equal(status.textContent,'');assert.match(error.textContent,/Changes committed/);assert.match(error.textContent,/do not repeat/);assert.deepEqual(events,[]);
  value.client.pending={descriptor:{command:'edit'}};value.recordResult=()=>{};value.finishSavedEdit=async result=>events.push(result);const result={references:[{id:'user',revision:'4'}]};
  await value.confirmRecovered(value.library,result,()=>{});assert.deepEqual(events,[result]);
});

test('Slow saved selection retains one double-click intent but not a failed or obsolete selection',async()=>{
  for(const mode of ['good','generation','session','closed','failure']){
    const {value,row,item}=fixture(),opened=[];let release;const gate=new Promise(resolve=>{release=resolve;});
    value.run=async(_dialog,operation)=>{value.working=true;try{await operation(()=>{});}catch(error){assert.notEqual(mode,'good');assert.equal(error.code,mode==='failure'?'library_unavailable':'library_session_changed');}finally{value.working=false;}};
    value.client.get=async()=>{await gate;if(mode==='failure')throw {code:'library_unavailable'};return item;};value.activateSavedRow=(source,action)=>{assert.equal(action,'load');opened.push(source);};value.beginSavedEdit=()=>assert.fail('Double-click must not edit');
    const selecting=value.selectLibraryItem(item,row,{detail:1});value.doubleClickSaved(row);value.doubleClickSaved(row);assert.equal(value.itemSelection.pendingLoad,true);
    if(mode==='generation')value.pageScope.generation='10';if(mode==='session')value.librarySession++;if(mode==='closed')value.library.open=false;
    release();await selecting;assert.deepEqual(opened,mode==='good'?[row]:[]);
  }
});
