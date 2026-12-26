import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {ApplicationCategorySettings} from '../../custom_components/vestahome/frontend/application-category-settings.js';
import {categoryDeleteReview} from '../../custom_components/vestahome/frontend/category-delete-review.js';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {LibraryNames} from '../../custom_components/vestahome/frontend/library-names.js';
import {readPresentedRotations} from '../../custom_components/vestahome/frontend/rotation-metadata.js';

const root='11111111-1111-4111-8111-111111111111',folder='22222222-2222-4222-8222-222222222222',collection='33333333-3333-4333-8333-333333333333',item='44444444-4444-4444-8444-444444444444';

// Parse product template markup at the DOM boundary; all controls, admission,
// metadata, modal and edit behavior below belong to the production components.
async function fixture(action){return withRecordDom(async document=>{
  const create=document.createElement;
  document.createElement=tag=>{const node=create(tag);let markup='';Object.defineProperty(node,'innerHTML',{get:()=>markup,set:value=>{markup=value;node.replaceChildren();const stack=[node],pattern=/<(\/?)([a-z][\w-]*)([^>]*)>/gi;let match,last=0;
    while((match=pattern.exec(value))){const text=value.slice(last,match.index).trim();if(text)stack.at(-1).textContent+=text;last=pattern.lastIndex;if(match[1]){if(stack.length>1)stack.pop();continue;}const child=document.createElement(match[2]);for(const [,name,attribute]of match[3].matchAll(/([\w-]+)(?:="([^"]*)")?/g)){child.setAttribute(name,attribute??'');if(name==='class')child.className=attribute;if(name==='id')child.id=attribute;if(name==='hidden')child.hidden=true;}stack.at(-1).append(child);if(!['input','hr','br','path'].includes(match[2])&&!match[3].endsWith('/'))stack.push(child);}
  }});return node;};
  const host=document.createElement('div'),shadowRoot=document.createElement('div'),dialog=document.createElement('dialog');dialog.open=true;dialog.append(host);shadowRoot.append(dialog);
  const calls=[],state={generation:'5',revision:'7',canManage:true,categories:[{id:root,name:'Rotations',parent:null,revision:'1'},{id:folder,name:'Weather',parent:root,revision:'2'}],items:[]};
  const client={owned:true,busy:false,unresolved:false,status:async()=>({state:'ready'}),ownedPolicy:async()=>({collection,generation:state.generation,policy_revision:state.revision,manage_categories:state.canManage}),
    page:async()=>({generation:state.generation,entries:[{id:'board-folder',revision:'1',name:'Boards category',active_count:'0'}],next_cursor:null}),
    readRequest:async(args,check)=>{check();calls.push({type:'request',args});const page=entries=>({format:1,generation:state.generation,entries,next:null});
      const count=identity=>state.items.filter(row=>row.category_id===identity).length;
      if(args.op==='rotation_category_counts')return page(state.categories.map(row=>({...row,active_count:count(row.id)})));
      if(args.op==='rotation_category_review')return {collection,generation:state.generation,policy_revision:state.revision,category:state.categories.find(row=>row.id===args.category_id),rotations:count(args.category_id),folders:state.categories.filter(row=>row.parent===args.category_id).length};
      return {...page(state.items),categories:page(state.categories),observation_policy_revision:state.revision};},
    mutate:async(command,args,options)=>{calls.push({command,args,options});return {status:'committed',references:[]};}};
  const library={client,working:false,savedId:'saved',names:new LibraryNames({maximumUtf16Units:80,trimCodePoints:[32],ordinalUpperPairs:Array.from({length:26},(_,i)=>[97+i,65+i])}),buttons(){},recordResult(){}};
  const settings={workspace:{shadowRoot,isConnected:true,hass:{connection:{}},libraryPanel:library},dialog,pageName:'categories',q:selector=>selector==='[data-category-settings]'?host:null};
  const app=new ApplicationCategorySettings(settings);await action({app,settings,state,client,calls,document,library,boards:app.sections.get('boards').panel,rotations:app.sections.get('rotations').panel});
});}

test('Application category sections share real inline rows and keep exactly one open',()=>fixture(async({app,boards,rotations})=>{
  await app.open();assert.equal(app.selected,'boards');assert.equal(boards.q('[data-category-rows]').children[0].className,'settings-category-row');
  boards.editing='board-folder';boards.draw();
  await app.sections.get('boards').header.onclick();assert.equal(boards.editing,null);assert.equal(boards.page,null);assert.equal(app.selected,'rotations');
  assert.equal(app.sections.get('rotations').header.getAttribute('aria-expanded'),'true');assert.equal(app.sections.get('boards').body.hidden,true);
  assert.equal(rotations.q('[data-category-rows]').children.length,1);const row=rotations.q('[data-category-rows]').children[0];
  assert.equal(row.dataset.categoryId,folder);assert.equal(row.children[2].className,'muted');assert.equal(row.draggable,true);
  await row.children[3].children[0].click();const editing=rotations.q('[data-category-rows]').children[0];assert.equal(editing.children[1].value,'Weather');
  assert.deepEqual(editing.children[3].children.map(button=>button.dataset.buttonFamily),['Secondary','Primary']);
  await app.sections.get('rotations').header.onclick();assert.equal(app.selected,'boards');assert.equal(rotations.editing,null);assert.equal(rotations.page,null);
}));

for(const section of ['boards','rotations']){
  test(section+' category loading does not flash footer status while the real read is pending',()=>fixture(async({app,boards,rotations,library})=>{
    const panel=section==='boards'?boards:rotations,key=section==='boards'?'metadata':'snapshot',original=panel[key].bind(panel);
    let enter,release;const entered=new Promise(resolve=>enter=resolve),held=new Promise(resolve=>release=resolve);
    panel[key]=async valid=>{const page=await original(valid);enter();await held;return page;};
    const work=section==='boards'?app.open():app.switchTo('rotations');
    try{await entered;assert.equal(panel.busy,true);assert.equal(library.working,false);assert.equal(panel.q('[data-category-status]').textContent,'');}
    finally{release();await work;}
    assert.equal(library.working,false);assert.equal(panel.q('[data-category-status]').textContent,'');
  }));
  test(section+' category read failures remain visible with the routine status suppressed',()=>fixture(async({app,boards,rotations})=>{
    const panel=section==='boards'?boards:rotations,key=section==='boards'?'metadata':'snapshot';
    panel[key]=async()=>{throw {code:'synthetic_failure'};};
    if(section==='boards')await app.open();else await app.switchTo('rotations');
    assert.ok(panel.q('[data-category-error]').textContent);assert.equal(panel.q('[data-category-status]').textContent,'');
  }));
}

test('Rehosted footer controls retain section ownership and independent feedback',()=>fixture(async({app,document,boards,rotations})=>{
  const footer=document.createElement('div');for(const row of app.sections.values())footer.append(row.footer);
  await app.open();await app.switchTo('rotations');
  assert.equal(boards.q('[data-category-status]').closest('[data-category-footer]').dataset.categoryFooter,'boards');
  assert.equal(rotations.q('[data-category-status]').closest('[data-category-footer]').dataset.categoryFooter,'rotations');
  assert.equal(boards.q('[data-category-status]').textContent,'');assert.equal(app.sections.get('boards').footer.hidden,true);
  assert.equal(rotations.q('[data-category-refresh]').dataset.buttonFamily,'Secondary');
}));

test('Rotation add uses the protected root and captured generation without editing a board draft',()=>fixture(async({app,rotations,calls})=>{
  await app.switchTo('rotations');rotations.create.showModal();rotations.create.querySelector('input').value='  New category  ';await rotations.add();
  const writes=calls.filter(call=>call.command);assert.equal(writes.length,1);assert.equal(writes[0].command,'rotation_add_category');assert.equal(writes[0].args.parent,root);assert.equal(writes[0].args.name,'New category');assert.equal(writes[0].options.expectedGeneration,'5');assert.equal(rotations.create.open,false);
  assert.equal(rotations.q('[data-category-status]').textContent,'');
}));

test('Rotation empty removal rereads the operation scope and skips confirmation',()=>fixture(async({app,rotations,calls,state})=>{
  await app.switchTo('rotations');const entry=rotations.page.entries.find(row=>row.id===folder);state.generation='6';
  rotations.confirmRemoval=()=>assert.fail('No confirmation for zero items');await rotations.beginRemove(entry);
  const {command,args,options:{review,checkCurrent,...options}}=calls.find(call=>call.command);
  assert.deepEqual({command,args,options},{command:'rotation_delete_category',args:{identity:folder,revision:'2'},options:{expectedGeneration:'6',expectedCollection:collection,expectedPolicyRevision:'7'}});
  assert.equal(review({command,arguments:args},false),true);
  assert.equal(review({command,arguments:args},true),false);
  assert.throws(checkCurrent);
}));

test('Rotation nonempty deletion reviews fresh counts; cancel never writes',()=>fixture(async({app,rotations,calls,state})=>{
  await app.switchTo('rotations');state.generation='6';state.items=[{id:item,category_id:folder}];let reviewed;
  rotations.confirmRemoval=async(_title,help)=>{reviewed=help;return null;};await rotations.beginRemove(rotations.page.entries.find(row=>row.id===folder));
  assert.match(reviewed,/1 rotation.*both products.*Deleted/);assert.equal(calls.filter(call=>call.command).length,0);
}));

test('Settings asks before moving only a subcategory to a nested parent',()=>fixture(async({app,rotations,calls,state})=>{
  state.categories.push({id:item,name:'Nested',parent:folder,revision:'1'},{id:collection,name:'Child',parent:item,revision:'1'});
  await app.switchTo('rotations');
  const entry=rotations.page.entries.find(row=>row.id===item);
  assert.equal(entry.active_count,0);
  let reviewed;
  rotations.confirmRemoval=async(title,help)=>{reviewed={title,help};return 'remove';};
  await rotations.beginRemove(entry);
  assert.match(reviewed.title,/Nested/);assert.equal(reviewed.help,'Move 1 subcategory to Weather?');
  const {command,args,options}=calls.find(call=>call.command);
  assert.equal(options.review({command,arguments:args},true),true);
  assert.equal(options.review({command,arguments:{...args,revision:'2'}},true),false);
  assert.equal(options.review({command,arguments:args},false),false);
}));

test('Stale revision and mixed authority/generation stop category deletion before dispatch',()=>fixture(async({app,rotations,calls,state,client})=>{
  await app.switchTo('rotations');const entry={...rotations.page.entries.find(row=>row.id===folder)};state.categories[1].revision='3';await rotations.beginRemove(entry);assert.equal(calls.filter(call=>call.command).length,0);
  state.categories[1].revision='2';let reads=0;client.ownedPolicy=async()=>({collection,generation:'5',policy_revision:String(++reads)});
  await rotations.beginRemove(entry);assert.equal(calls.filter(call=>call.command).length,0);assert.ok(rotations.q('[data-category-error]').textContent);
}));

test('Unknown rotation mutation retains the shared receipt and never adopts success or retries',()=>fixture(async({app,rotations,client,calls})=>{
  await app.switchTo('rotations');rotations.create.showModal();rotations.create.querySelector('input').value='Name';
  client.mutate=async()=>{client.unresolved=true;client.pending={descriptor:{command:'rotation_add_category'},phase:'unknown'};return {status:'unknown'};};
  await rotations.add();assert.equal(rotations.create.open,true);assert.equal(client.pending.phase,'unknown');assert.equal(rotations.q('[data-category-outcome]').hidden,false);assert.equal(rotations.q('[data-category-status]').textContent,'');
  const before=calls.length;await rotations.add();assert.equal(calls.length,before);
}));

test('Closing while a category read waits retires rows and prevents later adoption',()=>fixture(async({app,rotations,client})=>{
  let resolve;const gate=new Promise(done=>resolve=done);client.ownedPolicy=()=>gate;
  const opening=app.switchTo('rotations');app.close();resolve({collection,generation:'5',policy_revision:'7'});await opening;
  assert.equal(rotations.page,null);assert.equal(rotations.q('[data-category-rows]').children.length,0);
}));

test('Settings reads indexed category counts without owning Library selection or requesting item pages',()=>fixture(async({app,rotations,state,client,calls,document,library})=>{
  state.items=[{id:item,category_id:folder,trashed:false,created_utc:'2026-11-01T00:00:00Z'}];
  const [categories,items]=await readPresentedRotations(client,()=>{},await client.ownedPolicy());
  const navigation=new RotationNavigation(document.createElement('nav'),document.createElement('select'),()=>assert.fail('Settings selected a Library category'));
  navigation.update(categories.entries,items.entries,{collection,generation:'5',policyRevision:'7'});
  navigation.selected=folder;
  library.rotation={navigation};
  await app.switchTo('rotations');
  assert.deepEqual(calls.filter(call=>call.type==='request').map(call=>call.args.op),['rotation_items','rotation_category_counts']);
  assert.equal(rotations.page.entries.find(row=>row.id===folder).active_count,1);
  assert.equal(navigation.selected,folder);
  const owner={};library.workOwner=owner;library.working=true;
  await rotations.open();app.close();
  assert.equal(library.workOwner,owner);assert.equal(library.working,true);
  assert.equal(navigation.selected,folder);
}));

test('Board deletion uses fresh counts, reviewed disposition and no inline removal panel',()=>fixture(async({app,boards,client,calls,state})=>{
  await app.open();state.generation='6';client.page=async()=>({generation:'6',entries:[{id:'board-folder',revision:'1',name:'Boards category',active_count:'2'}],next_cursor:null});
  boards.confirmRemoval=async entry=>{assert.equal(entry.active_count,'2');return 'delete';};await boards.beginRemove(boards.page.entries[0]);
  assert.deepEqual(calls.find(call=>call.command).args,{identity:'board-folder',revision:'1',generation:'6',disposition:'delete'});
  assert.equal(boards.host.querySelector('.category-removal'),null);
}));

test('Board category sorting reuses the verified complete order and verifies once after commit',()=>fixture(async({app,boards,client,calls,state})=>{
  const category=(id,name)=>({id,name,revision:'1',active_count:'0'});
  const rows=[category(folder,'Weather'),category(item,'News'),category('saved','Saved')];
  let reads=0;
  client.page=async(_op,{cursor})=>{
    reads++;
    return {generation:state.generation,entries:cursor?rows.slice(1):rows.slice(0,1),next_cursor:cursor?null:'next'};
  };
  await app.open();
  assert.equal(reads,2);
  await boards.reorder(boards.page.entries[0],1);
  assert.equal(reads,4,'Only the post-commit category verification should reread pages.');
  assert.deepEqual(calls.find(call=>call.command),{command:'reorder_categories',args:{identities:[item,folder,'saved'],generation:'5'},
    options:{expectedGeneration:'5',expectedCollection:collection,expectedPolicyRevision:'7'}});
  const count=calls.length;
  await boards.reorder(boards.page.entries[0],null,{target:item,after:true,generation:'4'});
  assert.equal(calls.length,count);
  assert.equal(reads,4);
  assert.match(boards.q('[data-category-error]').textContent,/Library changed/);
}));

test('Shared category deletion modal uses Accent title, separate help and ordered action families',()=>fixture(async({boards})=>{
  const pending=categoryDeleteReview(boards,"Delete category 'Weather'?",'It contains 2 boards.',[['Keep boards in Saved','keep','Primary'],['Delete all boards','delete','Destructive']]);
  const dialog=boards.review;assert.equal(dialog.querySelector('h2').textContent,"Delete category 'Weather'?");assert.equal(dialog.querySelector('p').textContent,'It contains 2 boards.');assert.deepEqual(dialog.querySelector('footer').children.map(button=>button.dataset.buttonFamily),['Primary','Destructive','Secondary']);
  dialog.querySelector('footer').children[2].click();assert.equal(await pending,null);assert.equal(boards.review,null);assert.equal(dialog.open,false);
}));

test('A retired Settings operation cannot clear the reopened Library operation owner',()=>fixture(async({boards,library})=>{
  let resolve;const pending=boards.run(()=>new Promise(done=>resolve=done));const replacement={};library.workOwner=replacement;library.working=true;resolve();await pending;
  assert.equal(library.workOwner,replacement);assert.equal(library.working,true);
}));

test('Detached row actions cannot start an edit or write after closing and reopening its section',()=>fixture(async({app,rotations,calls})=>{
  await app.switchTo('rotations');const row=rotations.q('[data-category-rows]').children[0],oldEdit=row.children[3].children[0],oldDelete=row.children[3].children[1];
  oldEdit.click();const oldInput=rotations.q('[data-category-rows]').children[0].children[1];
  await app.switchTo('boards');await app.switchTo('rotations');const before=calls.length;oldEdit.click();oldDelete.click();oldInput.onkeydown({key:'Enter',preventDefault(){}});assert.equal(rotations.editing,null);assert.equal(calls.length,before);
}));

test('Rotation rename preserves parent/revision, rejects IME submit and cancels on outside pointer',()=>fixture(async({app,rotations,calls,settings,document})=>{
  await app.switchTo('rotations');const row=rotations.q('[data-category-rows]').children[0];row.children[3].children[0].click();
  let editing=rotations.q('[data-category-rows]').children[0];editing.children[1].value='  Forecast  ';
  editing.children[1].onkeydown({key:'Enter',isComposing:true});assert.equal(calls.filter(call=>call.command).length,0);
  await editing.children[3].children[1].click();
  const {command,args,options:{checkCurrent,...options}}=calls.find(call=>call.command);
  assert.equal(typeof checkCurrent,'function');
  assert.deepEqual({command,args,options},{command:'rotation_update_category',args:{identity:folder,revision:'2',name:'Forecast',parent:root},options:{expectedGeneration:'5',expectedCollection:collection,expectedPolicyRevision:'7'}});
  assert.equal(rotations.q('[data-category-status]').textContent,'');rotations.q('[data-category-rows]').children[0].children[3].children[0].click();
  settings.dialog.listeners.get('pointerdown')({target:document.createElement('div')});assert.equal(rotations.editing,null);
}));

const extra='55555555-5555-4555-8555-555555555555';
function localStorageFor(panel){const data=new Map();panel.order.storage=()=>({getItem:key=>data.get(key)??null,setItem:(key,value)=>data.set(key,value)});return data;}

test('Settings keyboard order persists identities and immediately updates the actual Library navigation/picker',()=>fixture(async({app,rotations,state,calls,document,library})=>{
  const storage=localStorageFor(rotations);state.categories.push({id:extra,name:'Zebra',parent:root,revision:'1'});await app.switchTo('rotations');
  const rail=document.createElement('nav'),select=document.createElement('select'),host=document.createElement('div'),picker=document.createElement('select');picker.dataset.rotationCategory='';host.append(picker);
  const navigation=new RotationNavigation(rail,select,()=>assert.fail('Sorting must not load a draft'),{order:rotations.order});navigation.update(state.categories,[],{collection,generation:'5',policyRevision:'7'});navigation.selected=folder;picker.value=folder;
  library.rotation={navigation,host,applyCategoryOrder:RotationEditor.prototype.applyCategoryOrder};
  const row=rotations.q('[data-category-rows]').children[1];await row.onkeydown({target:row,key:'ArrowUp',altKey:true,preventDefault(){},stopPropagation(){}});
  assert.deepEqual(rotations.page.entries.map(row=>row.id),[root,extra,folder]);assert.deepEqual(navigation.options.map(row=>row.id),[root,extra,folder]);assert.equal(navigation.selected,folder);assert.equal(picker.value,folder);assert.equal(calls.some(call=>call.command),false);assert.equal(rotations.q('[data-category-status]').textContent,'');assert.equal(JSON.parse([...storage.values()][0]).identities[0],extra);
  await app.switchTo('boards');await app.switchTo('rotations');assert.deepEqual(rotations.page.entries.map(row=>row.id),[root,extra,folder]);
}));

test('Settings pointer ordering uses the common insertion marker and leaves shared metadata unchanged',()=>fixture(async({app,rotations,state,calls})=>{
  localStorageFor(rotations);state.categories.push({id:extra,name:'Zebra',parent:folder,revision:'1'});await app.switchTo('rotations');const before=structuredClone(state.categories),rows=rotations.q('[data-category-rows]').children,source=rows[1],target=rows[0],data={setData(){}};
  source.ondragstart({target:source.children[0],dataTransfer:data,preventDefault(){}});const hover={clientY:1,dataTransfer:data,preventDefault(){}};target.ondragover(hover);assert.equal(target.dataset.categoryDrop,'before');await target.ondrop(hover);
  assert.equal(rotations.page.entries[1].id,extra);assert.deepEqual(state.categories,before);assert.equal(calls.some(call=>call.command),false);assert.equal(rotations.drag,null);
}));

test('Settings stale generation, authority and local preference revisions cannot persist a new order',()=>fixture(async({app,rotations,state})=>{
  const storage=localStorageFor(rotations);state.categories.push({id:extra,name:'Zebra',parent:root,revision:'1'});await app.switchTo('rotations');const entry=rotations.page.entries[1];
  state.generation='6';await rotations.reorder(entry,1);assert.equal(storage.size,0);state.generation='5';state.revision='8';await rotations.reorder(entry,1);assert.equal(storage.size,0);state.revision='7';
  rotations.order.write(collection,[extra,folder],0);const before=[...storage];await rotations.reorder(entry,1);assert.deepEqual([...storage],before);
}));

test('Settings close during reorder validation writes no preference; denied storage reports session-only order',()=>fixture(async({app,rotations,state,client})=>{
  const storage=localStorageFor(rotations);state.categories.push({id:extra,name:'Zebra',parent:root,revision:'1'});await app.switchTo('rotations');let resolve;const previous=client.ownedPolicy;client.ownedPolicy=()=>new Promise(done=>resolve=done);
  const pending=rotations.reorder(rotations.page.entries[1],1);app.close();resolve({collection,generation:'5',policy_revision:'7'});await pending;assert.equal(storage.size,0);
  client.ownedPolicy=previous;await app.open();rotations.order.storage=()=>{throw Error('denied');};await rotations.reorder(rotations.page.entries[1],1);assert.equal(rotations.page.entries[1].id,extra);assert.match(rotations.q('[data-category-status]').textContent,/session only/);
}));
