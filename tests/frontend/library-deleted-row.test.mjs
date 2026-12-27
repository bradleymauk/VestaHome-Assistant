import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/shared-labels.js';
import {BOARD_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';

test('Deleted uses the common frame and keeps bundled metadata outside its action track',()=>withDocument(()=>{
  const {value,row,item}=fixture(true),wrapper=value.deletedBoardRow(item,row);
  assert.equal(wrapper.dataset.recordListRow,'');assert.equal(wrapper.children[0].dataset.recordListSelection,'');
  assert.equal(wrapper.children[1].dataset.recordListActions,'');assert.equal(row.children.at(-1).className,'deleted-board-origin');
  const restore=wrapper.children[1].children[1];assert.equal(restore.dataset.buttonFamily,'Primary');assert.equal(restore.className,'primary');
}));

// Metadata/command ownership doubles, not native layout or browser focus proof.
function node(tag='div') {
  const classes=new Set();return {tag,children:[],dataset:{},attributes:{},isConnected:true,open:true,focused:0,classList:{toggle(key,on){if(on)classes.add(key);else classes.delete(key);},contains:key=>classes.has(key)},
    append(...children){for(const child of children){this.children.push(child);child.parentElement=this;}},
    prepend(...children){for(const child of children)child.parentElement=this;this.children.unshift(...children);},
    setAttribute(key,value){this.attributes[key]=value;},replaceChildren(...children){this.children=[];this.append(...children);},
    contains(child){return this===child||this.children.some(value=>value.contains(child));},
    querySelectorAll(selector){const all=this.children.flatMap(child=>[child,...child.querySelectorAll(selector)]);return all.filter(child=>selector==='button'?child.tag==='button':selector==='[data-deleted-actions]'?'deletedActions' in child.dataset:selector==='[data-item]'?'item' in child.dataset:false);},
    focus(){this.focused++;},close(){this.open=false;}};
}
async function withDocument(action) {
  const prior=globalThis.document;globalThis.document={createElement:tag=>node(tag)};
  try{await action();}finally{if(prior===undefined)delete globalThis.document;else globalThis.document=prior;}
}
function fixture(original=false) {
  const value=Object.create(LibraryPanel.prototype),library=node(),purge=node(),nodes=new Map(),events=[];
  const control=key=>{if(!nodes.has(key))nodes.set(key,node());return nodes.get(key);};library.querySelector=purge.querySelector=control;
  const item={id:'target',name:'<Recovery target>',revision:'3',category_id:'category',is_original:original,trashed:true,hidden:original,purged:false,replacement_id:original?'replacement':null,message:{synthetic:true}},row=node('button');row.dataset.item=item.id;library.append(row);
  Object.assign(value,{library,purge,selected:{id:'previous',is_original:!original},pageEntries:[item],pageScope:{generation:'9',category_id:null},categoryPage:{generation:'9'},view:'deleted',deletedSelection:new Set(['previous']),epoch:1,librarySession:2,undo:[],workspace:{isConnected:true},
    client:{catalog:true,unresolved:false,get:async(id,op)=>{events.push({id,op});return {...item,name:item.name+' (restored 1)'};},page:async(op,args)=>{events.push({op,args});return {generation:'9'};}}});
  value.run=async(_dialog,operation)=>operation(()=>{});value.show=dialog=>{assert.equal(dialog,purge);events.push('review');};value.board=value.closeInlineSaved=value.drawGraphicColors=()=>{};
  value.client.originalReview=async()=>({generation:'9',overlay_revision:'3',target_id:'replacement'});
  value.mutation=async(command,args)=>{events.push({command,args});return {references:[{id:item.id,revision:'4'}]};};value.categories=value.items=async()=>{};
  return {value,row,item,library,purge,events,nodes};
}

test('Deleted rows use shared WPF type/restore labels and sibling permanent-delete then restore controls',()=>withDocument(async()=>{
  assert.equal(UI_LABELS.RestoreMessage,'restore');assert.equal(BOARD_LABELS.PermanentlyDeleteItem,'Permanently delete board');
  for(const original of [false,true]){
    const {value,row,item}=fixture(original);item.category_name=original?'Holidays':'Custom category';const wrapper=value.deletedBoardRow(item,row),type=row.children[1].children[1],actions=wrapper.children[1];
    const buttons=actions.children.filter(control=>control.tag==='button');
    const category=wrapper.children[0].children[1].children.find(child=>'boardCategoryName' in child.dataset);
    assert.equal(wrapper.dataset.deletedRow,item.id);assert.equal(type.textContent,'deleted: date unavailable');assert.equal(category.textContent,item.category_name);assert.equal(category.title,item.category_name);assert.equal(row.attributes['aria-describedby'],type.id);assert.equal(row.children[1].children[0].textContent,item.name);assert.equal(row.children[1].innerHTML,undefined);
    assert.deepEqual(buttons.map(control=>control.dataset.deletedAction),['purge','restore']);assert.equal(buttons[1].textContent,'restore');assert.equal(buttons[0].attributes['aria-label'],'Permanently delete board — '+item.name);assert.ok(row.children.every(child=>child.tag!=='button'));
    const calls=[];value.activateDeletedRow=(source,command)=>calls.push([source,command]);let stopped=0;for(const control of buttons){control.onclick({stopPropagation(){stopped++;}});control.ondblclick({stopPropagation(){stopped++;}});}assert.deepEqual(calls,[[row,'purge'],[row,'restore']]);assert.equal(stopped,4);
  }
}));

test('Deleted renders Windows timestamp precision without rejecting the row',()=>withDocument(async()=>{
  const {value,row,item}=fixture();
  item.deleted_utc='2026-11-08T00:24:57.4652760Z';
  value.deletedBoardRow(item,row);
  const date=row.children[1].children[1];
  assert.equal(date.dateTime,item.deleted_utc);
  assert.match(date.textContent,/^deleted: .+\d+:\d{2}/);
}));

test('Restoring an unselected user row targets that row even if a different original was selected',async()=>{
  const {value,row,events,nodes}=fixture();await value.activateDeletedRow(row,'restore');
  assert.deepEqual(events.slice(0,3),[{id:'target',op:'get'},{op:'page_items',args:{category_id:null,trashed:true,limit:1}},{command:'restore',args:{identity:'target',revision:'3'}}]);assert.equal(events.includes('review'),false);assert.equal(nodes.get('[data-status]').textContent,'');assert.equal(value.selected,null);assert.equal(value.deletedActionCapture,null);
});

test('Native bundled recovery permits restore but cannot offer or start a denied purge',()=>withDocument(async()=>{
  const {value,row,item,library,events}=fixture(true);value.client.owned=true;
  const wrapper=value.deletedBoardRow(item,row);library.replaceChildren(wrapper);value.syncDeletedRowActions();
  const [purge,restore]=wrapper.children[1].children.filter(control=>control.tag==='button');
  assert.equal(purge.disabled,true);assert.equal(purge.title,BOARD_LABELS.BundledRestoreOnly);assert.equal(restore.disabled,false);
  await value.activateDeletedRow(row,'purge');assert.deepEqual(events,[]);
}));

test('Uncontested originals restore directly, while stale conflict reads never mutate',async()=>{
  for(const linked of [null,'already-deleted']){const {value,row,events,nodes}=fixture(true);value.client.originalReview=async()=>({generation:'9',overlay_revision:'3',linked_id:linked,target_id:null});await value.activateDeletedRow(row,'restore');assert.equal(events.includes('review'),false);assert.equal(events.find(event=>event.command)?.command,'restore_original');assert.equal(nodes.get('[data-status]').textContent,'');}
  for(const review of [{generation:'10',overlay_revision:'3',target_id:null},{generation:'9',overlay_revision:'4',target_id:null}]){const {value,row,events}=fixture(true);value.client.originalReview=async()=>review;await assert.rejects(value.activateDeletedRow(row,'restore'),{code:'stale_generation'});assert.equal(events.some(event=>event.command),false);}
});

test('Original restoration and both purge types require exact named Cancel-focused review before mutation',()=>withDocument(async()=>{
  for(const [original,command] of [[true,'restore'],[true,'purge'],[false,'purge']]){
    const {value,row,item,events,nodes}=fixture(original);await value.activateDeletedRow(row,command);
    assert.equal(events.some(event=>event.command),false);assert.equal(nodes.get('[data-close]').focused,1);assert.match(nodes.get('[data-recovery-items]').children[0].textContent,/<Recovery target>/);assert.equal(value.purgeTarget.id,'target');
    if(command==='restore')assert.match(nodes.get('p').textContent,/active saved replacement.*Deleted/);else{assert.equal(nodes.get('p').textContent,'Delete the 1 selected board? This cannot be undone.');assert.equal(nodes.get('[data-recovery-items]').children[0].textContent,value.purgeTarget.name);}
    value.pageScope.generation='10';await value.confirmItemAction();const mutation=events.find(event=>event.command);assert.deepEqual(mutation,{command:original?command+'_original':command,args:{identity:item.id,revision:item.revision,...(original?{generation:'9'}:{})}});assert.equal(value.purge.open,false);
  }
}));

test('Busy uncertain multiple wrong-view and detached Deleted rows cannot start actions',async()=>{
  for(const mode of ['busy','uncertain','multiple','view','detached','unknown']){
    const {value,row,events}=fixture();if(mode==='busy')value.working=true;if(mode==='uncertain')value.client.unresolved=true;if(mode==='multiple')value.deletedSelection.add('target');if(mode==='view')value.view='saved';if(mode==='detached')row.isConnected=false;if(mode==='unknown')value.pageEntries=[];
    for(const command of ['restore','purge'])await value.activateDeletedRow(row,command);assert.deepEqual(events,[]);
  }
});

test('A named purge review confirms only its prepared board while the dialog remains open',()=>withDocument(async()=>{
  const {value,row,item,purge,events}=fixture();
  value.pageScope.authority={collection:'collection',policy_revision:'1'};
  value.client.owned=true;
  value.client.ownedPolicy=async()=>({...value.pageScope.authority,generation:'9'});
  value.client.get=async()=>item;
  let writes=0,checkCurrent;
  value.mutation=async(command,args,_valid,options)=>{
    checkCurrent=options.checkCurrent;
    assert.equal(options.expectedCollection,'collection');
    assert.equal(options.expectedPolicyRevision,'1');
    assert.equal(options.expectedGeneration,'9');
    const descriptor={command,arguments:args};
    assert.equal(options.review({...descriptor,command:'restore'}),false);
    for(const change of [{identity:'other'},{revision:'4'},{extra:true}])
      assert.equal(options.review({command,arguments:{...args,...change}}),false);
    assert.equal(options.review(descriptor),true);
    writes++;
    return {};
  };
  await value.activateDeletedRow(row,'purge');
  assert.deepEqual(events,['review']);
  assert.equal(writes,0);
  await value.confirmItemAction();
  assert.equal(writes,1);
  assert.equal(purge.open,false);
  assert.throws(checkCurrent,{code:'library_session_changed'});
}));

test('A disjoint Deleted Board purge queues behind Restore and still requires its own confirmation',()=>withDocument(async()=>{
  const {value,row,item,library,events}=fixture();
  const other={...item,id:'other',name:'Other board',can_purge:true},otherRow=node('button');otherRow.dataset.item=other.id;library.append(otherRow);
  value.pageEntries.push(other);value.pageScope.authority={collection:'collection',policy_revision:'1'};
  let generation='9',release,started;
  const held=new Promise(resolve=>{release=resolve;}),restoring=new Promise(resolve=>{started=resolve;});
  value.client.owned=true;value.client.ownedPolicy=async()=>({collection:'collection',policy_revision:'1',generation});
  value.client.get=async id=>id===item.id?item:other;
  value.run=async(_dialog,operation)=>{value.working=true;try{await operation(()=>{});return true;}finally{value.working=false;}};
  value.buttons=()=>{};
  value.mutation=async(command,args,_valid,options)=>{events.push({command,args,options});if(command==='restore'){started();await held;generation='10';}return {};};
  const restore=value.activateDeletedRow(row,'restore');await restoring;
  await value.activateDeletedRow(otherRow,'purge');
  assert.equal(events.length,1);
  release();await restore;
  assert.equal(events.at(-1),'review');assert.equal(value.purgeTarget.id,other.id);
  await value.confirmItemAction();
  const purges=events.filter(event=>event.command==='purge');
  assert.equal(purges.length,1);assert.equal(purges[0].options.expectedGeneration,'10');
}));

test('A confirmed queued ordinary purge uses fresh authority and the captured revision after leaving Deleted',async()=>{
  for(const changed of [false,true]){
    const {value,row,item,events}=fixture();
    value.client.owned=true;value.pageScope.authority={collection:'collection',policy_revision:'1'};
    value.client.ownedPolicy=async()=>({collection:'collection',policy_revision:'1',generation:'10'});
    value.client.get=async()=>({...item,revision:changed?'4':item.revision});
    const target=value.deletedRowTarget(row,'purge'),selected=value.selected;
    value.view='saved';
    const execute=value.dispatchDeletedRow(target,'purge',{queued:true});
    if(changed)await assert.rejects(execute,{code:'stale_revision'});
    else await execute;
    assert.deepEqual(events,changed?[]:[{command:'purge',args:{identity:item.id,revision:item.revision}}]);
    assert.equal(value.selected,selected);
  }
});

test('Changed type lifecycle revision category generation session or purge state cannot acquire review or mutate',()=>withDocument(async()=>{
  for(const mode of ['type','active','revision','category','generation','session','purged']){
    const {value,row,item,events}=fixture(true);value.client.get=async()=>{if(mode==='session')value.librarySession++;return {...item,...({type:{is_original:false},active:{hidden:false},revision:{revision:'4'},category:{category_id:'other'},purged:{purged:true}}[mode]||{})};};if(mode==='generation')value.client.page=async()=>({generation:'10'});
    await assert.rejects(value.activateDeletedRow(row,'purge'),{code:mode==='session'?'library_session_changed':mode==='generation'?'stale_generation':'stale_revision'});assert.equal(events.includes('review'),false);assert.equal(events.some(event=>event.command),false);
  }
}));

test('Permanent deletion refresh failure reports committed state and removes only its undo reference without payload reads',async()=>{
  const {value,nodes}=fixture();value.undo=[{id:'target'},{id:'keep'}];value.client.get=()=>assert.fail('No purged payload read');value.categories=async()=>{throw {code:'library_unavailable'};};
  await value.finishDeletedAction({id:'target',name:'Target',command:'purge',is_original:false},{references:[]},()=>{});assert.deepEqual(value.undo,[{id:'keep'}]);assert.equal(nodes.get('[data-status]').textContent,'');assert.match(nodes.get('[data-error]').textContent,/committed.*do not repeat/);
});

test('Lost single-action reply uses its retained capture for refresh-only reconciliation, never a new mutation',async()=>{
  const {value,events}=fixture(true);value.deletedActionCapture={id:'target',name:'Target',is_original:true,command:'restore_original'};value.client.pending={descriptor:{command:'restore_original',arguments:{identity:'target'}}};value.recordResult=()=>{};
  await value.confirmRecovered(value.library,{references:[]},()=>{});assert.equal(events.some(event=>event.command),false);assert.equal(value.deletedActionCapture,null);assert.equal(value.purge.open,false);
});

test('Deleted groups hide for multiple selection and disable all actions while busy or uncertain',()=>withDocument(async()=>{
  const {value,row,item,library}=fixture(),wrapper=value.deletedBoardRow(item,row);library.replaceChildren(wrapper);const actions=wrapper.children[1];
  value.syncDeletedRowActions();assert.equal(actions.hidden,false);assert.ok(actions.children.every(control=>!control.disabled));value.working=true;value.syncDeletedRowActions();assert.ok(actions.children.every(control=>control.disabled));value.working=false;value.client.unresolved=true;value.syncDeletedRowActions();assert.ok(actions.children.every(control=>control.disabled));value.client.unresolved=false;value.deletedSelection.add('target');value.syncDeletedRowActions();assert.equal(actions.hidden,true);value.deletedSelection.clear();value.syncDeletedRowActions();assert.equal(actions.hidden,false);
}));

test('Bundled Deleted rows retain their app mark when collapsed and expanded',()=>withDocument(async()=>{
  const {value,row,item}=fixture(true);value.deletedBoardRow(item,row);const origin=row.children.at(-1);
  assert.equal(origin.className,'deleted-board-origin');assert.equal(origin.children[0].className,'bundled-row-label');
  assert.match(origin.children[0].innerHTML,/<svg.*viewBox="0 0 24 24"/);assert.equal(origin.children[0].children[0].textContent,'bundled');
  value.deletedSelection.clear();value.syncDeletedRowActions();assert.equal(origin.children[0].children[0].textContent,'bundled');
}));

test('Deleted row whitespace forwards selection with modifiers but nested controls do not',()=>withDocument(async()=>{
  const {value,row,item}=fixture(),wrapper=value.deletedBoardRow(item,row);let observed;
  row.onclick=event=>{observed=event;};const event={ctrlKey:true,shiftKey:true,target:{closest:()=>null}};
  wrapper.onclick(event);assert.equal(observed,event);observed=null;
  wrapper.onclick({...event,target:{closest:()=>({})}});assert.equal(observed,null);
}));
