import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryCapturedLabel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {BOARD_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';

// Routing/ownership doubles, not browser layout or native focus evidence.
function node(tag='div') {
  return {tag,children:[],dataset:{},attributes:{},isConnected:true,open:true,
    append(...children){for(const child of children){this.children.push(child);child.parentElement=this;}},
    setAttribute(key,value){this.attributes[key]=value;},replaceChildren(...children){this.children=[];this.append(...children);},
    contains(child){return this===child||this.children.some(value=>value.contains(child));},
    querySelectorAll(selector){const all=this.children.flatMap(child=>[child,...child.querySelectorAll(selector)]);return all.filter(child=>selector==='button'?child.tag==='button':selector==='[data-saved-actions]'?'savedActions' in child.dataset:selector==='[data-item]'?'item' in child.dataset:false);},
    closest(selector){if(selector==='[data-saved-row],[data-deleted-row]')return this.parentElement;return null;},
    remove(){const host=this.parentElement;if(host)host.children=host.children.filter(child=>child!==this);this.isConnected=false;},
    close(){this.open=false;}};
}
async function withDocument(action) {
  const prior=globalThis.document;globalThis.document={createElement:tag=>node(tag)};
  try{await action();}finally{if(prior===undefined)delete globalThis.document;else globalThis.document=prior;}
}
test('Saved and Deleted expand exactly one verified board in its row, lazily reusing it until selection changes',()=>withDocument(async()=>{
  for(const view of ['saved','deleted']){
    const {value,row,item,library}=fixture(),host=node();host.append(row);library.replaceChildren(host);value.view=view;
    item.message={bits:Array.from({length:6},()=>Array(22).fill('Blank'))};value.metadata={display:{}};
    value.selected=item;value.savedSelection=new Set([item.id]);value.deletedSelection=new Set([item.id]);let renders=0;value.board=(element,message)=>{renders++;assert.equal(message,item.message);element.setAttribute('role','img');};
    value.syncInlineLibraryPreview();const preview=value.inlineBoardPreview.element;
    assert.equal(preview.parentElement,host);assert.equal(preview.attributes.role,'img');assert.equal(host.children.at(-1),preview);
    value.syncInlineLibraryPreview();assert.equal(renders,1);assert.equal(value.inlineBoardPreview.element,preview);
    (view==='saved'?value.savedSelection:value.deletedSelection).add('another');value.syncInlineLibraryPreview();assert.equal(value.inlineBoardPreview,null);assert.equal(host.children.includes(preview),false);
    (view==='saved'?value.savedSelection:value.deletedSelection).delete('another');value.syncInlineLibraryPreview();assert.equal(renders,2);
    value.inlineSaved={};value.syncInlineLibraryPreview();assert.equal(value.inlineBoardPreview,null);
    value.inlineSaved=null;value.view='boards';value.syncInlineLibraryPreview();assert.equal(value.inlineBoardPreview,null);
  }
}));

function fixture() {
  const value=Object.create(LibraryPanel.prototype),library=node(),nodes=new Map(),events=[];
  library.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,{textContent:'',tabIndex:0});return nodes.get(selector);};
  const item={id:'target',name:'<Named board>',revision:'3',category_id:'category',is_original:false,trashed:false,captured_utc:'2026-01-01T00:00:00Z',category_name:'Saved',message:{synthetic:'target'}},row=node('button');row.dataset.item=item.id;library.append(row);
  Object.assign(value,{library,selected:{...item,id:'previous',message:{synthetic:'previous'}},pageEntries:[item],pageScope:{generation:'9',category_id:null,users_only:true},categoryPage:{generation:'9'},view:'saved',savedSelection:new Set(['previous']),epoch:1,librarySession:2,undo:[],workspace:{isConnected:true,values:new Set(),draft:{load:message=>events.push(message)},edit:operation=>operation()},
    client:{catalog:true,unresolved:false,get:async(id,op)=>{events.push({id,op});return {...item};},page:async(op,args)=>{events.push({op,args});return {generation:'9'};}}});
  value.run=async(_dialog,action)=>action(()=>{});value.mutation=async(command,args)=>{events.push({command,args});return {references:[{id:item.id,revision:'4'}]};};value.categories=value.items=async()=>{};value.closeInlineSaved=value.drawGraphicColors=()=>{};
  return {value,row,item,library,events,nodes};
}

test('Saved rows order trash, pencil and Playground actions without nested buttons or name HTML',()=>withDocument(async()=>{
  const {value,row,item}=fixture(),wrapper=value.savedBoardRow(item,row),actions=wrapper.children[1];
  assert.equal(wrapper.dataset.savedRow,item.id);assert.equal(wrapper.children[0].className,'saved-row-selection');assert.equal(wrapper.children[0].children[0],row);assert.equal(row.children.filter(child=>child.tag==='button').length,0);assert.equal(actions.attributes.role,'group');assert.equal(actions.attributes['aria-label'],item.name+' actions');
  assert.deepEqual(actions.children.map(button=>button.dataset.savedAction),['delete','edit','load']);assert.deepEqual(actions.children.map(button=>button.title),[BOARD_LABELS.DeleteSavedMessages,UI_LABELS.LibraryCategoryEdit,UI_LABELS.LoadSavedMessageTooltip]);
  assert.equal(actions.children[2].className,'primary');
  assert.ok(actions.children.every(button=>button.attributes['aria-label'].endsWith(' — '+item.name)));assert.ok(actions.children.every(button=>!button.innerHTML?.includes(item.name)));
  const calls=[];value.activateSavedRow=(source,action)=>calls.push([source,action]);let stopped=0;for(const button of actions.children){await button.onclick({stopPropagation(){stopped++;}});button.ondblclick({stopPropagation(){stopped++;}});}
  assert.deepEqual(calls,[[row,'delete'],[row,'edit'],[row,'load']]);assert.equal(stopped,6);
}));

test('Saved time uses local culture while UTC metadata and category text stay exact and accessible',()=>withDocument(async()=>{
  const {value,row,item}=fixture();item.category_name='<Birthday>';const wrapper=value.savedBoardRow(item,row),time=row.children[1].children[1],category=wrapper.children[0].children[1];
  const name=category.children.find(child=>'boardCategoryName' in child.dataset);
  assert.equal(time.tag,'time');assert.equal(time.dateTime,item.captured_utc);assert.equal(time.title,item.captured_utc);assert.equal(name.textContent,'<Birthday>');assert.equal(name.title,'<Birthday>');assert.equal(name.innerHTML,undefined);assert.equal(row.attributes['aria-describedby'],time.id+' '+category.id);
  for(const locale of ['en-US','en-GB'])assert.equal(libraryCapturedLabel(item.captured_utc,locale),new Intl.DateTimeFormat(locale,{year:'numeric',month:'long',day:'numeric',hour:'numeric',minute:'2-digit'}).format(new Date(item.captured_utc)));
  assert.throws(()=>libraryCapturedLabel('2026-02-30T00:00:00Z'),{code:'invalid_library_response'});
}));

test('An unselected Saved row deletes only its captured identity after revision and projected-generation reads',async()=>{
  const {value,row,events}=fixture();await value.activateSavedRow(row,'delete');
  assert.deepEqual(events,[{id:'target',op:'get'},{op:'page_items',args:{category_id:null,trashed:false,limit:1,users_only:true}},{command:'delete',args:{identity:'target',revision:'3'}}]);
});

test('An unselected Saved row loads its verified board, never a previously selected board or a Publish command',async()=>{
  const {value,row,item,events}=fixture();await value.activateSavedRow(row,'load');assert.deepEqual(events.at(-1),item.message);assert.equal(value.loaded,true);assert.equal(value.library.open,false);assert.equal(events.some(event=>event.command),false);
});

test('Saved Edit routes directly to the clicked row without changing selection or invoking Save',async()=>{
  const {value,row,events}=fixture(),previous=value.selected;value.beginSavedEdit=source=>events.push(source);await value.activateSavedRow(row,'edit');assert.deepEqual(events,[row]);assert.equal(value.selected,previous);
});

test('Busy uncertain multiple editing original wrong-view or detached rows cannot invoke row actions',async()=>{
  for(const mode of ['busy','uncertain','multiple','editing','original','view','detached','unknown']){
    const {value,row,item,events}=fixture();if(mode==='busy')value.working=true;if(mode==='uncertain')value.client.unresolved=true;if(mode==='multiple')value.savedSelection.add('target');if(mode==='editing')value.inlineSaved={};if(mode==='original')item.is_original=true;if(mode==='view')value.view='boards';if(mode==='detached')row.isConnected=false;if(mode==='unknown')value.pageEntries=[];
    value.beginSavedEdit=()=>assert.fail('Blocked Edit');for(const action of ['edit','delete','load'])await value.activateSavedRow(row,action);assert.deepEqual(events,[]);
  }
});

test('Changed row revision generation connection session or projection cannot delete or load',async()=>{
  for(const action of ['delete','load'])for(const mode of ['revision','generation','session','projection']){
    const {value,row,item,events}=fixture();if(mode==='revision')value.client.get=async()=>({...item,revision:'4'});if(mode==='generation')value.client.page=async()=>({generation:'10'});if(mode==='session')value.client.get=async()=>{value.librarySession++;return item;};if(mode==='projection')value.client.get=async()=>{value.pageScope.users_only=false;return item;};
    await assert.rejects(value.activateSavedRow(row,action),{code:mode==='revision'?'stale_revision':mode==='session'?'library_session_changed':'stale_generation'});assert.equal(events.some(event=>event.command||event.synthetic),false);assert.equal(value.library.open,true);
  }
});

test('Saved row groups hide for multiple selection or inline editing and lock every action on busy or uncertain outcomes',()=>withDocument(async()=>{
  const {value,row,item,library}=fixture(),wrapper=value.savedBoardRow(item,row);library.replaceChildren(wrapper);const group=wrapper.children[1];
  value.syncSavedRowActions();assert.equal(group.hidden,false);assert.ok(group.children.every(button=>!button.disabled));
  assert.equal(wrapper.dataset.selected,'false');
  value.savedSelection=new Set([item.id]);value.syncSavedRowActions();assert.equal(wrapper.dataset.selected,'true');
  value.savedSelection=new Set(['previous']);value.syncSavedRowActions();assert.equal(wrapper.dataset.selected,'false');
  value.working=true;value.syncSavedRowActions();assert.ok(group.children.every(button=>button.disabled));value.working=false;value.client.unresolved=true;value.syncSavedRowActions();assert.ok(group.children.every(button=>button.disabled));
  value.client.unresolved=false;value.savedSelection.add('target');value.syncSavedRowActions();assert.equal(group.hidden,true);value.savedSelection.clear();value.inlineSaved={};value.syncSavedRowActions();assert.equal(group.hidden,true);value.inlineSaved=null;value.syncSavedRowActions();assert.equal(group.hidden,false);assert.ok(group.children.every(button=>!button.disabled));
}));
