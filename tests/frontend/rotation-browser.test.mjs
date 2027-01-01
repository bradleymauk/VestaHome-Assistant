import test from 'node:test';
import './library-session.mjs';
import assert from 'node:assert/strict';
import {RotationBrowser,ROTATION_BROWSER_PAGE_SIZE} from '../../custom_components/vestahome/frontend/rotation-browser.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {RotationTargetPreview} from '../../custom_components/vestahome/frontend/rotation-target-preview.js';
import {recordRow} from '../../custom_components/vestahome/frontend/record-row.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
import {CarouselMutations} from '../../custom_components/vestahome/frontend/carousel-mutations.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';

test('Closing a Rotation menu restores focus only for the original current row',()=>withRecordDom(async document=>{
  const {browser,host,event,editor}=await contextFixture(document);
  const request=event();let focused=0;request.target.focus=()=>focused++;
  host.listeners.get('contextmenu')(request);
  browser.contextMenu.close();assert.equal(focused,1);
  host.listeners.get('contextmenu')(event());editor.epoch++;
  browser.contextMenu.close();assert.equal(focused,1);
}));

for(const product of ['Note','Flagship'])test(`Direct ${product} Rotation recovers the exact lost start reply without resending`,()=>withRecordDom(async()=>{
  const host=recordNode(),status=recordNode();status.dataset.rotationStatus='';host.append(status);
  const target={entry_id:'direct-'+product,name:product,product,publication_mode:'direct',shared_board:id(408)};
  const calls=[];
  const hass={user:{id:'rotation-owner',is_admin:true},connection:{connected:true},async callWS(wire){
    const payload=JSON.parse(wire.payload);calls.push(payload);
    if(payload.op==='rotation_start')throw Object.assign(new Error('lost reply'),{code:'disconnected'});
    return {payload:JSON.stringify({target_id:target.entry_id,original:{operation:payload.operation,state:'active'}})};
  }};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{
    owner:{client:{product},workspace:{_hass:hass,
      entryId:target.entry_id,capabilities:{boards:[target]},session:{entryId:target.entry_id},selectedBoard:{readiness:{ready:true}}}},
    host,target:{value:target.entry_id},entries:[{},{}],definition:()=>({entries:[{},{}]}),
    run:work=>work(()=>{}),sync(){},
  });
  const picker=editor.targetPreview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor});
  assert.equal(picker.key(target),target.entry_id);
  await assert.rejects(editor.publish(),{code:'disconnected'});
  const operation=editor.nativeOriginal();
  assert.equal(operation,calls[0].operation);
  await editor.publish();
  assert.equal(calls.length,1);
  await editor.reviewNativeOriginal();
  assert.deepEqual(calls.map(call=>call.op),['rotation_start','rotation_start_original']);
  assert.equal(calls[1].operation,operation);
  assert.equal(editor.nativeOriginal(),null);
}));

for(const product of ['Note','Flagship'])test(`Direct ${product} missing original reviews fresh Current twice and never resends`,()=>withRecordDom(async()=>{
  const status=recordNode(),host=recordNode();status.dataset.rotationStatus='';host.append(status);
  const target={entry_id:'missing-'+product,name:product,product,publication_mode:'direct'},operation=id(401),calls=[];
  const [rows,columns]=product==='Note'?[3,15]:[6,22];
  const frame={version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('Blank'))};
  let changed=true,reads=0;
  const hass={user:{id:'owner',is_admin:true},connection:{connected:true},async callWS(wire){
    if(wire.type==='vestahome/refresh'){
      assert.equal(wire.entry_id,target.entry_id);assert.equal(wire.product,product==='Note'?'Note':undefined);
      const current=structuredClone(frame);if(++reads%2===0&&changed)current.bits[0][0]='Heart';
      return {read_success:true,stale:false,current,publish_status:'idle',readback_status:'idle'};
    }
    const payload=JSON.parse(wire.payload);calls.push(payload.op);
    assert.equal(payload.operation,operation);
    return {payload:JSON.stringify({target_id:target.entry_id,original:null})};
  }};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{
    owner:{client:{product},workspace:{_hass:hass,entryId:target.entry_id,
      capabilities:{boards:[target]},values:new Set(['Blank','Heart'])}},
    target:{value:target.entry_id},host,run:work=>work(()=>{}),sync(){},reviewPublication:async value=>{
      assert.deepEqual(value.current,frame);return true;
    },
  });
  editor.retainNativeOriginal(editor.nativeOriginalKey(),operation);
  await editor.reviewNativeOriginal();assert.equal(editor.nativeOriginal(),operation);
  changed=false;await editor.reviewNativeOriginal();assert.equal(editor.nativeOriginal(),null);
  assert.equal(reads,4);
  assert.deepEqual(calls,Array(3).fill('rotation_start_original'));
}));

test('Direct Note Stop uses the exact reviewed run and only reads after a lost reply',()=>withRecordDom(async()=>{
  const host=recordNode(),status=recordNode();status.dataset.rotationStatus='';host.append(status);
  const target={entry_id:'direct-note',name:'Note',product:'Note',publication_mode:'direct'};
  const operation=id(400),calls=[];
  const hass={user:{id:'stop-owner',is_admin:true},connection:{connected:true},async callWS(wire){
    const payload=JSON.parse(wire.payload);calls.push(payload);
    if(payload.op==='rotation_stop')throw Object.assign(new Error('lost reply'),{code:'disconnected'});
    const original=payload.op==='rotation_active'?{operation,revision:7,state:'active'}:{operation,state:'interrupted'};
    return {payload:JSON.stringify({target_id:target.entry_id,original})};
  }};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{
    owner:{client:{product:'Note'},workspace:{_hass:hass,entryId:target.entry_id,capabilities:{boards:[target]}}},
    host,run:work=>work(()=>{}),sync(){},
  });
  await assert.rejects(editor.stopNativeRotation(),{code:'disconnected'});
  assert.deepEqual(calls[1],{target_id:target.entry_id,op:'rotation_stop',operation,revision:7});
  assert.equal(editor.nativeOriginal(editor.nativeOriginalKey('stop')),operation);
  await editor.stopNativeRotation();
  await editor.reviewNativeOriginal();
  assert.deepEqual(calls.map(call=>call.op),['rotation_active','rotation_stop','rotation_stop_original']);
  assert.equal(editor.nativeOriginal(editor.nativeOriginalKey('stop')),null);
}));

test('Note Rotation admits the selected compatible target and retires a held reply after reselection',async()=>{
  const first={entry_id:'note-one',product:'Note',name:'One',publication_mode:'direct'};
  const second={entry_id:'note-two',product:'Note',name:'Two',publication_mode:'direct'};
  const differentMode={entry_id:'note-connected',product:'Note',name:'Connected',publication_mode:'connected',shared_board:id(9)};
  const calls=[];
  let release;
  const hass={user:{id:'rotation-owner',is_admin:true},connection:{connected:true},callWS(wire){
    calls.push(JSON.parse(wire.payload));return new Promise(resolve=>release=resolve);
  }};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{
    owner:{client:{product:'Note'},workspace:{_hass:hass,entryId:first.entry_id,capabilities:{boards:[first,second,differentMode]},
      notePlayground:{available:true}}},
    target:{value:second.entry_id},
  });
  editor.targetPreview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor});
  assert.deepEqual(editor.targetPreview.choices(),[first,second]);
  const captured=editor.nativeRotationRequest(()=>{});
  const reading=captured.request({op:'rotation_active'});
  assert.equal(calls[0].target_id,second.entry_id);
  editor.target.value=first.entry_id;
  editor.targetSelectionRevision=1;
  release({payload:JSON.stringify({target_id:second.entry_id,original:null})});
  await assert.rejects(reading,{code:'connected_schedules_unavailable'});
});

async function contextFixture(document){
  const value=fixture(2),{browser,editor,host}=value,root=recordNode(),library=recordNode('dialog');
  library.open=true;library.append(host);root.append(library);editor.owner.library=library;editor.owner.librarySession='first';
  Object.assign(editor.owner.workspace,{isConnected:true,shadowRoot:root,ownerDocument:document});await browser.read(()=>{});
  const choice=host.querySelector('.record-row-select'),event=(key=null)=>({key,shiftKey:key==='F10',target:choice,preventDefault(){this.prevented=true;},stopPropagation(){this.stopped=true;}});
  return {...value,event,root};
}

test('Rotation Browse mouse and keyboard context menus route Edit, Copy and Delete to the existing row actions',()=>withRecordDom(async document=>{
  for(const key of [null,'ContextMenu','F10']){
    const {browser,host,event}=await contextFixture(document),calls=[];
    for(const action of ['edit','copy','remove'])browser[action]=row=>calls.push([action,row.id]);
    for(const [action,method]of [['edit','edit'],['copy','copy'],['delete','remove']]){
      const request=event(key);host.listeners.get(key?'keydown':'contextmenu')(request);assert.equal(request.prevented,true);assert.equal(request.stopped,true);
      const buttons=browser.contextMenu.menu.api.choices.querySelectorAll('button');assert.deepEqual(buttons.map(button=>button.dataset.contextAction),['edit','copy','delete']);
      buttons.find(button=>button.dataset.contextAction===action).click();assert.equal(calls.at(-1)[0],method);assert.equal(browser.contextMenu.menu.api.dialog.open,false);
    }
    assert.equal(calls.length,3);
  }
}));

test('Rotation Browse Delete and Enter use the selected row once and keep editor keys local',()=>withRecordDom(async document=>{
  const {browser,editor,host,event}=await contextFixture(document),row=browser.records.values().next().value,calls=[];
  editor.savedSelect.value=row.id;
  browser.edit=value=>calls.push(['edit',value.id]);browser.remove=value=>calls.push(['remove',value.id]);
  const listener=host.listeners.get('keydown');
  listener(event('Delete'));listener(event('Enter'));
  listener({...event('Delete'),repeat:true});listener({...event('Enter'),ctrlKey:true});
  const input=recordNode('input');host.querySelector('[data-record]').append(input);
  listener({...event('Delete'),target:input});listener({...event('Enter'),target:input});
  assert.deepEqual(calls,[['remove',row.id],['edit',row.id]]);
}));

test('Rotation context actions retire on page, generation, authority, session, connection or pending-state changes',()=>withRecordDom(async document=>{
  for(const retire of [value=>value.browser.epoch++,value=>value.editor.epoch++,value=>value.editor.navigation.generation='2',value=>value.editor.navigation.policyRevision='2',value=>value.editor.owner.librarySession='replacement',value=>value.editor.owner.workspace.isConnected=false,value=>value.editor.active=false,value=>value.editor.pending={},value=>value.editor.owner.client.unresolved=true,value=>value.browser.records.clear()]){
    const value=await contextFixture(document),{browser,host,event}=value;let invoked=0;browser.edit=browser.copy=browser.remove=()=>invoked++;
    host.listeners.get('contextmenu')(event());const action=browser.contextMenu.menu.api.choices.querySelectorAll('button')[0];retire(value);action.click();assert.equal(invoked,0);assert.equal(browser.contextMenu.menu.api.dialog.open,false);
  }
}));

test('Read-only rotation menus keep Copy, omit Edit, disable Delete and skip disabled keyboard targets',()=>withRecordDom(async document=>{
  const {browser,host,event,root}=await contextFixture(document);browser.records.values().next().value.can_edit=false;
  host.listeners.get('contextmenu')(event());const menu=browser.contextMenu.menu,buttons=menu.api.choices.querySelectorAll('button');
  assert.deepEqual(buttons.map(button=>button.dataset.contextAction),['copy','delete']);assert.equal(buttons[1].disabled,true);
  root.activeElement=buttons[0];menu.key({key:'ArrowDown',preventDefault(){}});assert.equal(buttons[0].tabIndex,0);assert.equal(buttons[1].tabIndex,-1);
  browser.clear();assert.equal(menu.api.dialog.open,false);let invoked=0;browser.copy=()=>invoked++;buttons[0].click();assert.equal(invoked,0);
}));

test('A queued rotation move hides its retained row, advances selection and returns on rejection',()=>withRecordDom(async()=>{
  const {browser,editor,host,items}=fixture(3);await browser.read(()=>{});
  const owner=editor.owner;owner.workspace.isConnected=true;owner.library={open:true};owner.librarySession='session';owner.admitsCarouselGesture=()=>true;
  for(const method of ['paintPendingBoard','isCarouselMovePending','isCarouselMutationPending'])owner[method]=LibraryPanel.prototype[method];
  const queue=new CarouselMutations(()=>browser.sync());owner.carouselMutations=queue;owner.getCarouselMutations=()=>queue;
  editor.savedSelect.value=items[0].id;
  let release;const held=new Promise(resolve=>release=resolve);
  const retained=host.querySelector('[data-record="'+items[0].id+'"]');
  assert.equal(browser.enqueue(browser.records.get(items[0].id),'move',()=>held),true);browser.sync();
  assert.equal(retained.dataset.movePending,'true');assert.equal(editor.savedSelect.value,items[1].id);
  assert.equal(retained.querySelector('.record-row-select').tabIndex,-1);
  assert.equal(host.querySelector('[data-record="'+items[1].id+'"]').querySelector('.record-row-select').tabIndex,0);
  release(false);await queue.task;
  assert.equal(retained.dataset.movePending,'false');assert.equal(browser.records.size,3);
  assert.equal(host.querySelector('[data-record="'+items[0].id+'"]'),retained);assert.equal(owner.invalidations,undefined);
}));

for(const retire of ['none','original','connection','product'])test(`Note Rotation gestures share the queue with the active client and fence ${retire}`,()=>withRecordDom(async()=>{
  const {browser,editor,items}=fixture(3);
  await browser.read(()=>{});
  const owner=editor.owner;
  Object.assign(owner,{library:{open:true},librarySession:'session',admitsCarouselGesture:LibraryPanel.prototype.admitsCarouselGesture});
  owner.workspace.isConnected=true;
  owner.client.owned=true;
  owner.client.unresolved=true;
  const previous=owner.client;
  const note=owner.client={owned:true,generation:3,unresolved:false,product:'Note'};
  const queue=owner.carouselMutations=new CarouselMutations(()=>browser.sync());
  owner.getCarouselMutations=()=>queue;
  let release;
  const held=new Promise(resolve=>release=resolve),executions=[];
  const [first,second]=items.map(item=>browser.records.get(item.id));
  assert.equal(browser.enqueue(first,'move',()=>{executions.push(first.id);return held;}),true);
  assert.equal(queue.active.client,note);
  assert.equal(owner.admitsCarouselGesture(previous),false);
  note.pending={phase:'executing',descriptor:{arguments:{identity:first.id}}};
  note.unresolved=true;
  assert.equal(browser.enqueue(second,'delete',()=>{executions.push(second.id);return true;}),true);
  assert.deepEqual(executions,[first.id]);
  note.unresolved=retire==='original';
  note.pending=note.unresolved?{phase:'unknown',descriptor:{arguments:{identity:first.id}}}:null;
  if(retire==='connection')note.generation++;
  if(retire==='product')owner.client=previous;
  release(true);
  await queue.task;
  assert.deepEqual(executions,retire==='none'?[first.id,second.id]:[first.id]);
  assert.equal(queue.pending.length,0);
}));

test('Opt-in move review follows asynchronous browser read and retired authority',()=>withRecordDom(async()=>{
  const {browser,editor}=fixture(1),states=[];
  editor.owner.moveBenchmark={sync(){states.push({authorized:browser.authorized(),records:browser.records.size});}};
  await browser.read(()=>{});assert.ok(states.some(row=>row.authorized&&row.records>0));
  editor.navigation.policyRevision='retired';browser.sync();assert.equal(states.at(-1).authorized,false);
}));

test('Rotation Browse labels a verified empty carousel and preserves its timing caption',()=>withRecordDom(async()=>{
  const {browser,host,items}=fixture(2);items[0].definition={...items[0].definition,entries:[]};
  await browser.read(()=>{});
  const empty=host.querySelector('[data-record="'+items[0].id+'"]'),populated=host.querySelector('[data-record="'+items[1].id+'"]');
  assert.equal(empty.querySelector('.rotation-carousel').children.length,1);
  assert.equal(empty.querySelector('.rotation-empty').textContent,'no boards included');
  assert.equal(empty.querySelector('[data-rotation-row-copy]').dataset.buttonFamily,'Icon');
  assert.ok(empty.querySelector('.rotation-record-timing').textContent);
  assert.equal(populated.querySelector('.rotation-empty'),null);
  assert.ok(populated.querySelector('[data-occurrence]'));
}));

test('Retained one-board rotations stay readable but publication buttons explain the two-board minimum',()=>withRecordDom(async()=>{
  const {browser,editor,host,items}=fixture(1),home=recordNode(),label=recordNode('label'),target=recordNode('select');label.append(target);home.append(label);editor.target=target;target.value=id(90);items[0].available=true;items[0].definition.entries=items[0].definition.entries.slice(0,1);
  await browser.read(()=>{});editor.savedSelect.value=items[0].id;browser.sync();assert.equal(host.querySelectorAll('[data-rendered]').length,1);for(const button of host.querySelectorAll('[data-rotation-publication]')){assert.equal(button.disabled,true);assert.match(button.title,/at least two/);}assert.equal(host.querySelector('[data-rotation-browser-status]'),null);
}));

test('Browse leaves original recovery and its announcement to the Library overlay',()=>withRecordDom(async()=>{
  const {browser,editor,host,items}=fixture(1),home=recordNode(),target=recordNode('select');
  const label=recordNode('label');label.append(target);home.append(label);editor.target=target;
  editor.pending={operation:'original'};
  await browser.read(()=>{});editor.savedSelect.value=items[0].id;browser.sync();
  assert.equal(host.querySelector('[data-rotation-browser-status]'),null);
  assert.deepEqual(host.querySelectorAll('[data-rotation-recovery]'),[]);
  assert.ok(host.querySelectorAll('[data-rotation-publication]').every(button=>button.disabled));
}));

for(const snapshot of [false,true])test((snapshot?'Snapshot':'Coordinator')+' Rotation review requires the same Current until acknowledgment',()=>withRecordDom(async()=>{
  const target=snapshot?VIRTUAL_NOTE_PLAYBACK_TARGET_ID:id(72);
  let revision=1;
  const {editor,items}=fixture(1,snapshot),status=recordNode('p'),requests=[];
  editor.product=snapshot?'Note':'Flagship';
  editor.host=recordNode();editor.notice=recordNode();
  status.dataset.rotationStatus='';status.textContent='Publication is not confirmed.';
  editor.notice.append(status);
  editor.pending={operation:id(71),collection:id(100),target};
  let board=items[0].definition.entries[0].message;
  editor.owner.workspace.values.add('A');
  editor.request=async(op,args)=>{
    requests.push([op,args]);
    if(op==='target_observed')return {format:1,collection:id(100),target,message:structuredClone(board),...(snapshot?{note:{revision}}:{})};
    if(op==='rotation_publish_acknowledge')return {archived:false,publisher:null,acknowledged_slots:0,state:'acknowledged',revision:'5',collection:id(100),target,operation:id(71)};
    return {archived:false,publisher:null,acknowledged_slots:0,state:'uncertain',revision:'4',collection:id(100),target,operation:id(71)};
  };
  editor.sync=()=>{};
  editor.reviewPublication=async()=>false;
  await RotationEditor.prototype.acknowledge.call(editor);
  assert.equal(editor.pending.operation,id(71));
  assert.equal(status.textContent,'Publication is not confirmed.');
  editor.reviewPublication=async()=>{
    if(snapshot)revision++;else{board=structuredClone(board);board.bits[0][0]='A';}return true;
  };
  await RotationEditor.prototype.acknowledge.call(editor);
  assert.equal(editor.pending.operation,id(71));
  assert.match(status.textContent,/Review it again/);
  assert.ok(requests.every(([operation])=>operation!=='rotation_publish_acknowledge'));
  requests.length=0;
  editor.reviewPublication=async()=>true;
  await RotationEditor.prototype.acknowledge.call(editor);
  assert.equal(editor.pending,null);
  assert.equal(status.textContent,'');
  assert.deepEqual(requests,[
    ['rotation_publish_original',{operation:id(71)}],
    ['target_observed',{target}],
    ['rotation_publish_original',{operation:id(71)}],
    ['target_observed',{target}],
    ['rotation_publish_acknowledge',{operation:id(71),revision:'4',confirmed:true}],
  ]);
}));

for(const stale of [false,true])test(`A ${stale?'stale':'verified late'} Rotation outcome ${stale?'keeps the original':'settles without another write'}`,()=>withRecordDom(async()=>{
  const {editor,items}=fixture(1),status=recordNode('p'),requests=[];
  editor.host=recordNode();editor.notice=recordNode();status.dataset.rotationStatus='';editor.notice.append(status);
  const pending=editor.pending={operation:id(71),collection:id(100),target:id(72)};
  let settled=false;
  editor.request=async op=>{
    requests.push(op);
    if(op==='target_observed'&&!settled)return {format:1,collection:pending.collection,target:pending.target,message:items[0].definition.entries[0].message};
    assert.equal(op,'rotation_publish_original');
    return {...pending,archived:false,publisher:null,acknowledged_slots:0,state:settled?'completed':'uncertain',revision:settled&&!stale?'5':'4'};
  };
  editor.sync=()=>{};
  editor.reviewPublication=async()=>{settled=true;return true;};
  await RotationEditor.prototype.acknowledge.call(editor);
  assert.equal(editor.pending,stale?pending:null);
  assert.deepEqual(requests,['rotation_publish_original','target_observed','rotation_publish_original']);
}));
function fixture(count=2,note=false){
  const rows=note?3:6,columns=note?15:22;
  const message={version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('Blank'))};
  const definition={...(note?{version:2,product:'Note'}:{version:1}),frequency_minutes:5,duration_minutes:20,
    entries:[1,2].map(n=>({id:id(n),board:id(99),message,transition:null}))};
  const items=Array.from({length:count},(_,n)=>({id:id(n+10),revision:'3',name:'Rotation '+n,category_id:id(3),created_utc:'2026-11-03T14:00:00Z',author:'Alex',author_accent:'#f59e0b',can_edit:true,trashed:false,definition})),calls=[],host=recordNode(),editor={active:true,epoch:1,entries:[{draft:'preserved'}],savedSelect:{value:''},rotationsNav:{open:true},navigation:{selected:'',items,byCategory:new Map([[id(3),items]])},
    owner:{working:false,client:{unresolved:false,async mutate(command,args){calls.push({command,args});return {status:'committed'};}},workspace:{values:new Set(['Blank'])},board(host,message){assert.equal(message.bits.length,rows);assert.equal(message.bits[0].length,columns);host.dataset.rendered='';}},
    async request(op,args){calls.push({op,args});return structuredClone(op==='rotation_get_batch'?{generation:args.generation,entries:args.identities.map(identity=>items.find(row=>row.id===identity))}:items.find(row=>row.id===args.identity));},selectSaved(){calls.push('selection');browser.sync();},load(){calls.push('edit');},retryRotationBrowse(){calls.push('refresh');},async refreshSources(){calls.push('refresh');},async run(action){this.owner.working=true;try{await action(()=>{if(this.retired)throw Error('retired');});}finally{this.owner.working=false;browser.sync();}}};
  Object.assign(editor.navigation,{loaded:true,collection:id(100),generation:'1',policyRevision:'1'});editor.owner.client.ownedPolicy=async()=>({collection:editor.navigation.collection,generation:editor.navigation.generation,policy_revision:editor.navigation.policyRevision});const browser=new RotationBrowser(editor,host);editor.browser=browser;editor.browse=RotationEditor.prototype.browse;return {browser,editor,host,items,calls};
}

async function backfillFixture(note=false,count=24){
  const value=fixture(count,note),{browser,editor,items}=value,nav=editor.navigation,owner=editor.owner;
  for(const item of items){Object.assign(item,{kind:'rotation',deleted_utc:null,private:false,available:true,tags:[],ownership:{private:false}});item.occurrences=item.definition.entries.map(entry=>({id:entry.id,board:entry.board,private:false,synced:true,last_saver:null}));}
  nav.selected=id(3);nav.categories=[{id:id(3)},{id:id(4)}];
  if(note){
    editor.owner.client.product='Note';
    editor.product='Note';
    editor.render=()=>{};
  }
  nav.update=(_categories,rows,scope)=>{Object.assign(nav,scope,{items:rows});nav.byCategory.set(id(3),rows.filter(row=>row.category_id===id(3)));};
  owner.view='boards';owner.library=recordNode('dialog');owner.library.open=true;owner.workspace.isConnected=true;
  owner.pageScope={category_id:null,trashed:false,generation:'1',authority:{collection:id(100),policy_revision:'1'}};owner.categoryPage={generation:'1'};
  let generation='1';owner.client.ownedPolicy=async()=>({collection:id(100),policy_revision:'1',generation});
  await browser.read(()=>{});value.calls.length=0;
  value.move=async index=>{
    const prior=nav.items.find(row=>row.id===items[index].id),{definition,occurrences,...metadata}=prior,row={...metadata,revision:'4',category_id:id(4)},base=nav.generation;
    generation=String(BigInt(base)+1n);
    const source={id:prior.id,revision:prior.revision,category_id:prior.category_id,trashed:false,can_edit:true};
    return RotationEditor.prototype.applyBrowseRotationDelta.call(editor,{generation,affected:null,references:[{id:row.id,revision:'4'}],delta:{format:1,collection:id(100),base_generation:base,generation,policy_revision:'1',category_order:null,entries:[],rotations:[row],definition_unchanged:true}},source,id(4),()=>{});
  };
  return value;
}

for(const note of [false,true])for(const action of ['rename','delete'])test(`${note?'Note':'Flagship'} editor ${action} retains the active window, counts and unaffected occurrences`,()=>withRecordDom(async()=>{
  const {browser,editor,items,calls}=await backfillFixture(note,3),nav=editor.navigation,prior=items[0],retained=browser.records.get(items[1].id);
  nav.window={category:id(3),counts:new Map([[id(3),12],[id(4),0]]),generation:'1',next:{generation:'1'}};
  editor.applyBrowseRotationDelta=RotationEditor.prototype.applyBrowseRotationDelta;
  editor.owner.client.ownedPolicy=async()=>({collection:nav.collection,policy_revision:'1',generation:'2'});
  editor.saved={id:prior.id,revision:prior.revision,category_id:prior.category_id};
  editor.savedSelect.value=prior.id;
  const {definition,occurrences,...metadata}=prior,deleting=action==='delete';
  const row={...metadata,revision:'4',...(deleting?{trashed:true,available:false,deleted_utc:'2026-11-04T10:00:00Z'}:{name:'Updated'})};
  const result={status:'committed',generation:'2',affected:null,references:[{id:prior.id,revision:'4'}],
    delta:{format:1,collection:nav.collection,base_generation:'1',generation:'2',policy_revision:'1',category_order:null,
      entries:[],rotations:[row],...(!deleting?{definition_unchanged:true}:{})}};
  if(deleting){
    editor.owner.client.mutate=async(command,args,options)=>{
      assert.equal(command,'rotation_delete');assert.equal(options.requestDelta,true);
      assert.deepEqual(args,{identity:prior.id,revision:prior.revision});return result;
    };
    let resets=0;editor.resetDraft=()=>{resets++;};
    await RotationEditor.prototype.delete.call(editor);
    assert.equal(resets,1);assert.equal(editor.saved,null);assert.equal(browser.records.has(prior.id),false);
  }else{
    const args={identity:prior.id,category_id:prior.category_id,name:row.name};
    const categories={collection:nav.collection,generation:'1',policyRevision:'1'};
    assert.equal(await RotationEditor.prototype.applyRotationSaveReceipt.call(editor,result,{args,categories,prior},()=>{}),true);
    assert.equal(browser.records.get(prior.id).name,row.name);
    assert.deepEqual(browser.records.get(prior.id).definition,definition);
  }
  assert.deepEqual(calls,[]);
  assert.equal(browser.verified.generation,'2');
  assert.equal(browser.records.get(items[1].id).occurrences,retained.occurrences);
  assert.equal(nav.window.next.generation,'2');
  assert.equal(nav.window.counts.get(id(3)),deleting?11:12);
}));

for(const note of [false,true])test(`${note?'Note':'Flagship'} queued exact move receipts keep rows stable and backfill three previews in one verified batch`,()=>withRecordDom(async()=>{
  const {browser,editor,host,items,calls,move}=await backfillFixture(note),list=host.children[0],retained=list.children[5],focus=retained.querySelector('.record-row-select');
  editor.savedSelect.value=items[5].id;editor.owner.workspace.shadowRoot={activeElement:focus};list.scrollTop=123;list.scrollLeft=17;
  const queue=new CarouselMutations(()=>browser.sync(),()=>browser.finishDeferredBackfill());editor.owner.carouselMutations=queue;
  for(let index=0;index<3;index++)assert.equal(queue.enqueue({id:items[index].id,type:'rotation',action:'move',current:()=>true,run:()=>move(index)}),true);
  await queue.task;
  assert.deepEqual(calls,[{op:'rotation_get_batch',args:{identities:items.slice(20,23).map(row=>row.id),generation:'4',presentation:true}}]);
  assert.equal(browser.records.size,20);assert.equal(browser.verified.generation,'4');assert.equal(editor.savedSelect.value,items[5].id);
  assert.equal(list.children[2],retained);assert.equal(list.scrollTop,123);assert.equal(list.scrollLeft,17);assert.equal(focus.focused,true);
}));

test('Deferred backfill never crosses unresolved original recovery, and resumes without replaying a write',()=>withRecordDom(async()=>{
  const {browser,editor,calls,items,move}=await backfillFixture();editor.owner.carouselMutations={active:{type:'rotation',action:'move'},pending:[{}]};
  assert.equal(await move(0),true);assert.equal(browser.records.size,20);assert.deepEqual(calls,[]);
  const pending=browser.records.get(items[20].id);
  assert.equal(pending.definition,undefined);assert.equal(browser.current(pending),false);assert.equal(browser.canQueue(pending,'move'),false);
  editor.owner.carouselMutations.active=null;editor.owner.carouselMutations.pending=[];editor.owner.client.unresolved=true;
  await browser.finishDeferredBackfill();assert.deepEqual(calls,[]);assert.equal(browser.records.get(items[20].id),pending);
  editor.owner.client.unresolved=false;await browser.finishDeferredBackfill();assert.equal(browser.records.size,20);assert.equal(calls.length,1);assert.equal(calls[0].op,'rotation_get');
  assert.ok(browser.records.get(items[20].id).definition);
}));

test('A retired Rotation response cannot clear an already verified view',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();await browser.read(()=>{});
  const previous=host.children[0],request=editor.request;
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  editor.owner.workspace._hass={connection:{connected:true}};
  editor.request=async(...args)=>{entered.resolve();await release.promise;return request(...args);};
  const read=browser.read(()=>{});
  await entered.promise;
  editor.owner.workspace._hass={connection:{connected:true}};
  release.resolve();
  await assert.rejects(read,{code:'owned_cancelled'});
  assert.equal(host.children[0],previous);
}));

test('Deferred backfill retires on close, respects newer category requests and keeps stale-generation refresh fallback',()=>withRecordDom(async()=>{
  for(const mode of ['close','category','stale']){
    const {browser,editor,calls,move}=await backfillFixture();editor.owner.carouselMutations={active:{type:'rotation',action:'move'},pending:[{}]};await move(0);
    editor.owner.carouselMutations.active=null;editor.owner.carouselMutations.pending=[];
    if(mode==='close'){browser.clear();await browser.finishDeferredBackfill();assert.deepEqual(calls,[]);assert.equal(browser.records.size,0);}
    if(mode==='category'){editor.navigation.selected='empty';await browser.browse();await browser.finishDeferredBackfill();assert.equal(browser.records.size,0);assert.equal(calls.length,0);}
    if(mode==='stale'){
      editor.owner.client.ownedPolicy=async()=>({collection:id(100),generation:'99',policy_revision:'1'});
      await browser.finishDeferredBackfill();
      assert.ok(calls.includes('refresh'));
      assert.equal(browser.records.size,ROTATION_BROWSER_PAGE_SIZE);
      assert.ok([...browser.records.values()].every(row=>!row.definition));
    }
  }
}));

test('Unchanged rotation control sync skips disabled writes but authority loss disables immediately',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture(20);await browser.read(()=>{});browser.sync();let writes=0;
  const controls=host.querySelectorAll('button');
  for(const control of controls){let disabled=control.disabled;Object.defineProperty(control,'disabled',{get:()=>disabled,set:value=>{writes++;disabled=value;}});}
  for(let index=0;index<6;index++)browser.sync();assert.equal(writes,0);
  editor.navigation.policyRevision='2';browser.sync();assert.ok(writes>0);assert.ok(controls.every(control=>control.disabled));
}));

test('Opening Browse with an older generation schedules one independent refresh',()=>withRecordDom(async()=>{
  const {editor,calls}=fixture();let foreground=0;
  editor.run=()=>{foreground++;};
  editor.owner.client.ownedPolicy=async()=>({collection:editor.navigation.collection,generation:'2',policy_revision:'1'});
  await editor.browse();
  assert.equal(foreground,0);
  assert.deepEqual(calls.map(call=>call.op??call),['refresh']);
}));

test('Rotation rows render bounded real carousels with author/name/date headers and themed actions',()=>withRecordDom(async()=>{
  const {browser,editor,host,items,calls}=fixture(25),previewRequestsAtProof=[];
  const read=editor.owner.client.ownedPolicy;
  editor.owner.client.ownedPolicy=()=>{previewRequestsAtProof.push(calls.length);return read();};
  await browser.read(()=>{});assert.deepEqual(calls,[{op:'rotation_get_batch',args:{identities:items.slice(0,20).map(row=>row.id),generation:'1',presentation:true}}]);assert.deepEqual(previewRequestsAtProof,[0,1]);assert.equal(browser.records.size,ROTATION_BROWSER_PAGE_SIZE);
  const row=host.querySelector('[data-record]');assert.equal(row.querySelector('.record-row-name').textContent,'Rotation 0');assert.equal(row.querySelector('.author-badge').attributes['aria-label'],'Alex');assert.doesNotMatch(row.querySelector('time').textContent,/:/);assert.equal(row.querySelectorAll('[data-rendered]').length,2);assert.equal(row.querySelector('[data-rotation-row-delete]').dataset.buttonFamily,'Destructive');assert.equal(row.querySelector('[data-rotation-row-edit]').dataset.buttonFamily,'Primary');
}));

test('A byte-limited batch reads only the missing suffix and verifies every returned definition',()=>withRecordDom(async()=>{
  const {browser,editor,items,calls}=fixture(3),read=editor.request;
  editor.request=async(...args)=>{
    const value=await read.apply(editor,args);
    if(args[0]==='rotation_get_batch')value.entries.length=1;
    return value;
  };
  await browser.read(()=>{});
  assert.deepEqual(calls.map(call=>[call.op,call.args.identity]),[
    ['rotation_get_batch',undefined],['rotation_get_batch',undefined],['rotation_get',items[2].id],
  ]);
  assert.equal(browser.records.size,3);
}));

test('A stale generation or out-of-order batch keeps only admitted metadata',()=>withRecordDom(async()=>{
  for(const reply of [items=>({generation:'2',entries:items}),items=>({generation:'1',entries:[...items].reverse()})]){
    const {browser,editor,items}=fixture();editor.request=async()=>reply(items);
    await assert.rejects(browser.read(()=>{}),error=>error.code==='stale_page');
    assert.deepEqual([...browser.records.keys()],items.map(row=>row.id));
    assert.ok([...browser.records.values()].every(row=>!row.definition&&!browser.current(row)));
  }
}));

test('A visible peer rotation can be copied without edit permission and a stale definition is refused',()=>withRecordDom(async()=>{
  const {browser,editor,items,host}=fixture(1);items[0].can_edit=false;
  let copied=null;
  editor.useHistory=async(read,current)=>{current();copied=await read(current,{collection:editor.navigation.collection});};
  await browser.read(()=>{});
  const copy=host.querySelector('[data-rotation-row-copy]');assert.equal(copy.disabled,false);
  assert.equal(host.querySelector('[data-rotation-row-edit]').disabled,true);
  await copy.onclick();assert.equal(copied.id,items[0].id);
  items[0].revision='4';await assert.rejects(copy.onclick(),{code:'stale_page'});
}));

test('A verified rotation-only move advances board and rotation scopes and reuses the definition',()=>withRecordDom(async()=>{
  const {browser,editor,items,calls}=fixture(1),nav=editor.navigation,owner=editor.owner,prior=items[0],destination=id(4);
  Object.assign(prior,{kind:'rotation',deleted_utc:null,private:false,available:true,tags:[],ownership:{private:false}});
  nav.categories=[{id:id(3)},{id:id(4)}];nav.update=(_categories,rows,scope)=>Object.assign(nav,scope,{items:rows});
  owner.view='boards';owner.client.catalog=true;
  owner.pageScope={category_id:null,trashed:false,generation:'1',authority:{collection:id(100),policy_revision:'1'}};
  owner.categoryPage={generation:'1'};
  await browser.read(()=>{});calls.length=0;
  owner.client.ownedPolicy=async()=>({collection:id(100),policy_revision:'1',generation:'2'});
  const {definition,...metadata}=prior,row={...metadata,revision:'4',category_id:destination};
  const result={generation:'2',affected:null,references:[{id:row.id,revision:'4'}],delta:{
    format:1,collection:id(100),base_generation:'1',generation:'2',policy_revision:'1',category_order:null,
    entries:[],rotations:[row],definition_unchanged:true,
  }};
  assert.equal(await RotationEditor.prototype.applyBrowseRotationDelta.call(editor,result,prior,destination,()=>{}),true);
  assert.equal(owner.pageScope.generation,'2');assert.deepEqual(browser.records.get(row.id).definition,definition);
  assert.equal(browser.records.get(row.id).category_id,destination);assert.deepEqual(calls,[]);
}));

test('A closed rotation-only move proof preserves unrelated occurrence previews without downloading them again',()=>withRecordDom(async()=>{
  const {browser,editor,items,calls,host}=fixture(2),nav=editor.navigation,owner=editor.owner,prior=items[0],destination=id(4);
  for(const item of items){Object.assign(item,{kind:'rotation',deleted_utc:null,private:false,available:true,tags:[],ownership:{private:false}});item.occurrences=item.definition.entries.map(entry=>({id:entry.id,board:entry.board,private:false,synced:true,last_saver:null}));}
  nav.categories=[{id:id(3)},{id:id(4)}];nav.update=(_categories,rows,scope)=>Object.assign(nav,scope,{items:rows});
  owner.view='boards';owner.client.catalog=true;
  owner.pageScope={category_id:null,trashed:false,generation:'1',authority:{collection:id(100),policy_revision:'1'}};owner.categoryPage={generation:'1'};
  await browser.read(()=>{});const retained=host.children[0].children[1],occurrences=browser.records.get(items[1].id).occurrences;
  calls.length=0;editor.request=()=>assert.fail('Verified unchanged occurrences must not be downloaded again');
  owner.client.ownedPolicy=async()=>({collection:id(100),policy_revision:'1',generation:'2'});
  const {definition,occurrences:sourceOccurrences,...metadata}=prior,row={...metadata,revision:'4',category_id:destination};
  const result={generation:'2',affected:null,references:[{id:row.id,revision:'4'}],delta:{format:1,collection:id(100),base_generation:'1',generation:'2',policy_revision:'1',category_order:null,entries:[],rotations:[row],definition_unchanged:true}};
  assert.equal(await RotationEditor.prototype.applyBrowseRotationDelta.call(editor,result,prior,destination,()=>{}),true);
  assert.equal(browser.verified.generation,'2');assert.deepEqual(browser.records.get(prior.id).definition,definition);
  assert.equal(browser.records.get(items[1].id).occurrences,occurrences);assert.equal(host.children[0].children[1],retained);
  assert.equal(browser.records.get(prior.id).occurrences.length,sourceOccurrences.length);assert.deepEqual(calls,[]);
}));

test('Changed or incomplete move proofs never advance occurrence-preview authority',()=>withRecordDom(async()=>{
  for(const field of ['definition_unchanged','collection','policy_revision','base_generation','generation']){
    const {browser,editor,items}=fixture(1),prior=items[0];await browser.read(()=>{});
    const proof={definition_unchanged:true,collection:editor.navigation.collection,policy_revision:'1',base_generation:'1',generation:'2'};
    proof[field]=field==='definition_unchanged'?false:field==='collection'?id(900):'9';
    browser.adoptMetadataChange(prior,{...prior,revision:'4'},proof);
    assert.equal(browser.verified.generation,'1',field);
  }
}));

test('Ctrl/Shift clicks inside carousels remain single-selection and never replace the draft',()=>withRecordDom(async()=>{
  const {browser,editor,host,calls,items}=fixture();await browser.read(()=>{});const draft=editor.entries;host.querySelectorAll('[data-occurrence]')[0].onclick({ctrlKey:true,shiftKey:true});assert.equal(editor.savedSelect.value,items[0].id);browser.select(browser.records.get(items[1].id));assert.equal(editor.savedSelect.value,items[1].id);assert.equal(host.querySelectorAll('[data-record]').filter(row=>row.dataset.selected==='true').length,1);assert.equal(editor.entries,draft);assert.equal(calls.includes('edit'),false);
}));

test('Modified row navigation moves focus without changing selection or invoking Edit',()=>withRecordDom(async()=>{
  const {browser,host,editor,items,calls}=fixture();await browser.read(()=>{});browser.select(browser.records.get(items[0].id));const first=host.querySelector('.record-row-select');let prevented=false;browser.key({target:first,key:'ArrowDown',ctrlKey:true,shiftKey:true,preventDefault(){prevented=true;},stopPropagation(){}});assert.equal(prevented,true);assert.equal(editor.savedSelect.value,items[0].id);assert.equal(host.querySelectorAll('[data-record]').filter(row=>row.dataset.selected==='true').length,1);assert.equal(host.querySelectorAll('.record-row-select')[1].focused,true);assert.equal(calls.includes('edit'),false);
}));

test('Explicitly unknown last-saver metadata never falls back to the owning group author',()=>withRecordDom(()=>{
  for(const last_saver of [null,{name:null,accent:null}]){const {row}=recordRow({id:'unknown',name:'Record',author:'Ownership name',last_saver,created_utc:null});const badge=row.querySelector('.author-badge');assert.equal(badge.textContent,'V');assert.equal(badge.title,undefined);assert.equal(row.querySelector('time').textContent,'date unavailable');}
}));

test('Row double-click and pencil share guarded Edit; nested actions do not invoke it twice',()=>withRecordDom(async()=>{
  const {browser,host,calls}=fixture();await browser.read(()=>{});const row=host.querySelector('[data-record]'),choice=row.querySelector('.record-row-select'),edit=row.querySelector('[data-rotation-row-edit]');row.ondblclick({target:choice});edit.onclick();assert.equal(calls.filter(call=>call==='edit').length,2);row.ondblclick({target:edit});assert.equal(calls.filter(call=>call==='edit').length,2);
}));

test('A stale revision, moved category or deleted record cannot leave partially enabled preview rows',()=>withRecordDom(async()=>{
  for(const changed of [{revision:'4'},{category_id:id(8)},{trashed:true}]){
    const {browser,editor,host,items}=fixture(1);
    editor.request=async()=>({...items[0],...changed});
    await assert.rejects(browser.read(()=>{}),/changed/);
    assert.equal(browser.records.size,1);
    assert.equal(browser.current(browser.records.get(items[0].id)),false);
    assert.equal(host.attributes['aria-busy'],undefined);
  }
}));

test('A busy preview keeps visible metadata but a revoked policy clears it',()=>withRecordDom(async()=>{
  const {browser,editor,host,items}=fixture();
  await browser.read(()=>{});
  editor.request=async()=>{throw Object.assign(new Error('Busy'),{code:'library_busy'});};
  await assert.rejects(browser.read(()=>{}),{code:'library_busy'});
  assert.deepEqual([...browser.records.keys()],items.map(row=>row.id));
  assert.ok([...browser.records.values()].every(row=>!row.definition));
  editor.owner.client.ownedPolicy=async()=>({collection:editor.navigation.collection,generation:'1',policy_revision:'2'});
  editor.request=async()=>structuredClone({generation:'1',entries:items});
  await assert.rejects(browser.read(()=>{}),{code:'connected_unauthorized'});
  assert.equal(browser.records.size,0);
  assert.equal(host.children.length,0);
  assert.equal(browser.authorized(),false);
  editor.request=()=>assert.fail('Preview requested before re-establishing authority');
  await assert.rejects(browser.read(()=>{}),{code:'connected_unauthorized'});
}));

test('Closing or changing folders during a preview read discards late private results',()=>withRecordDom(async()=>{
  for(const mode of ['close','folder']){
    const {browser,editor,host,items}=fixture(),entered=Promise.withResolvers(),reply=Promise.withResolvers();
    editor.request=()=>{entered.resolve();return reply.promise;};
    const pending=browser.read(()=>{});await entered.promise;
    if(mode==='close')browser.clear();else editor.navigation.selected='empty';
    reply.resolve(items[0]);await assert.rejects(pending,/changed/);
    assert.equal(host.children.length,0);assert.equal(browser.records.size,0);
  }
}));

test('Ordinary Rotation Browse shows metadata before its first verified preview',()=>withRecordDom(async()=>{
  const {browser,editor,items}=fixture();
  const entered=Promise.withResolvers(),release=Promise.withResolvers(),request=editor.request;
  editor.request=async(...args)=>{entered.resolve();await release.promise;return request(...args);};
  const pending=browser.read(()=>{});
  try{
    await entered.promise;
    assert.deepEqual([...browser.records.keys()],items.map(item=>item.id));
    assert.ok([...browser.records.values()].every(row=>!row.definition&&!browser.current(row)));
  }finally{release.resolve();}
  await pending;
  assert.ok([...browser.records.values()].every(row=>row.definition));
}));

test('Switching into Deleted during a live Browse read discards the active rows',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();
  const read=editor.request,entered=Promise.withResolvers(),reply=Promise.withResolvers();
  editor.request=async(...args)=>{entered.resolve();await reply.promise;return read.apply(editor,args);};
  const pending=browser.read(()=>{});await entered.promise;
  const library=recordNode('dialog');
  for(const key of ['status','category']){const field=recordNode();field.dataset[key]='';library.append(field);}
  Object.assign(editor,{target:recordNode('select'),savedSelect:recordNode('select'),close:RotationEditor.prototype.close,sync(){}});
  const epoch=editor.epoch;
  Object.assign(editor.owner,{library,rotation:editor,view:'boards',navigateLibraryItems(){}});
  await LibraryPanel.prototype.loadLibraryView.call(editor.owner,'deleted',()=>{});
  assert.equal(editor.active,false);assert.equal(editor.epoch,epoch+1);
  reply.resolve();
  await assert.rejects(pending,{code:'owned_cancelled'});
  assert.equal(browser.records.size,0);assert.equal(host.children.length,0);
}));

test('A pending rotation refresh prevents native drag from a retained row',()=>withRecordDom(async()=>{
  const {browser,editor,host,items}=fixture();
  await browser.read(()=>{});
  const row=host.querySelector('[data-record]');
  editor.refreshPending=true;
  let prevented=false;
  browser.startDrag(browser.records.get(items[0].id),row,{target:row,dataTransfer:{},
    preventDefault(){prevented=true;}});
  assert.equal(prevented,true);assert.equal(browser.drag,undefined);
}));

test('A held Saved category read retains disabled verified carousels and reuses unchanged rows and scroll on adoption',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();await browser.read(()=>{});const list=host.querySelector('.rotation-browser-rows'),row=host.querySelector('[data-record]'),carousel=row.querySelector('[data-occurrence]');list.scrollTop=153;
  let finish;const original=editor.request;editor.request=async(...args)=>{await new Promise(resolve=>finish=resolve);return original.apply(editor,args);};
  const pending=browser.read(()=>{},{reset:false});await Promise.resolve();assert.equal(host.querySelector('[data-record]'),row);assert.equal(carousel.disabled,true);assert.equal(browser.current(browser.records.values().next().value),false);
  editor.request=original;finish();await pending;assert.equal(host.querySelector('[data-record]'),row);assert.equal(row.querySelector('[data-occurrence]'),carousel);assert.equal(list.scrollTop,153);assert.equal(carousel.disabled,false);
}));
test('Authority turnover after Saved point reads clears retained rows instead of adopting their payloads',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();await browser.read(()=>{});editor.owner.client.ownedPolicy=async()=>({collection:id(100),generation:'1',policy_revision:'2'});
  await assert.rejects(browser.read(()=>{}),/changed/);assert.equal(browser.records.size,0);assert.equal(host.querySelectorAll('[data-record]').length,0);
}));

test('Scrolling extends verified rotations without paging buttons or replacing retained rows',()=>withRecordDom(async()=>{
  const {browser,host,editor,calls}=fixture(24);editor.owner.workspace.isConnected=true;await browser.read(()=>{});
  const list=host.querySelector('.rotation-browser-rows'),first=host.querySelector('[data-record]');list.clientHeight=400;list.scrollHeight=800;list.scrollTop=400;calls.length=0;
  await browser.more();assert.equal(browser.offset,0);assert.equal(browser.records.size,24);assert.equal(host.querySelector('[data-record]'),first);assert.equal(list.scrollTop,400);
  assert.equal(host.querySelectorAll('[data-rotation-page]').length,0);assert.equal(calls.filter(row=>row.op==='rotation_get_batch').length,1);
  assert.equal(calls.find(row=>row.op==='rotation_get_batch').args.identities.length,4);assert.equal(browser.more(),undefined);
}));

test('Deleting a browse row captures its revision, preserves the editable draft and holds noncommitted results',()=>withRecordDom(async()=>{
  for(const committed of [true,false]){const {browser,editor,items,calls}=fixture();await browser.read(()=>{});const value=browser.records.get(items[0].id),draft=editor.entries;editor.saved={id:value.id,revision:value.revision};editor.owner.client.mutate=async(command,args)=>{calls.push({command,args});return {status:committed?'committed':'uncertain'};};await browser.remove(value);assert.equal(editor.entries,draft);assert.deepEqual(calls.find(call=>call.command).args,{identity:value.id,revision:'3'});assert.equal(calls.includes('refresh'),committed);assert.equal(editor.saved===null,committed);}
}));

test('Empty folders use secondary empty text and busy/retired rows cannot act',()=>withRecordDom(async()=>{
  const {browser,editor,host,items,calls}=fixture();await browser.read(()=>{});const value=browser.records.get(items[0].id);editor.owner.working=true;browser.select(value);await browser.remove(value);assert.equal(editor.savedSelect.value,'');assert.equal(calls.some(call=>call.command),false);editor.owner.working=false;editor.navigation.selected='empty';await browser.read(()=>{});assert.equal(host.querySelector('.rotation-browser-empty').textContent,'no Flagship rotations in this category');assert.equal(host.querySelector('.rotation-browser-empty').className.includes('text-secondary'),true);
}));

test('Rotation drag carries only a scoped identity and Escape retires the gesture without changing the draft',()=>withRecordDom(async()=>{
  const {browser,editor,host,items}=fixture();editor.scope='scope';editor.owner.library=recordNode();await browser.read(()=>{});
  const value=browser.records.get(items[0].id),row=host.querySelector('[data-record]'),choice=row.querySelector('.record-row-select'),data=new Map();
  const event={target:choice,preventDefault(){assert.fail('Valid drag rejected');},stopPropagation(){},dataTransfer:{clearData(){data.clear();},setData:(key,value)=>data.set(key,value)}};
  assert.equal(choice.draggable,true);row.ondragstart(event);
  assert.deepEqual([...data],[['text/vestahome-rotation','scope:'+value.id]]);assert.equal(event.dataTransfer.effectAllowed,'move');assert.equal(browser.drag.revision,'3');
  browser.key({key:'Escape',preventDefault(){},stopPropagation(){}});assert.equal(browser.drag,null);assert.equal(editor.entries[0].draft,'preserved');
  let prevented=false;
  row.ondragstart({...event,target:row.querySelector('[data-rotation-row-edit]'),preventDefault(){prevented=true;}});
  assert.equal(prevented,true);assert.equal(browser.drag,null);
  editor.owner.working=true;browser.sync();assert.equal(choice.draggable,false);assert.equal(row.draggable,false);
}));

test('Dragging an empty rotation by its name shows a visible name preview',()=>withRecordDom(async document=>{
  const {browser,editor,host,items}=fixture();editor.scope='scope';editor.owner.library=recordNode();
  items[0].definition={...items[0].definition,entries:[]};
  await browser.read(()=>{});
  const row=host.querySelector('[data-record]'),choice=row.querySelector('.record-row-select'),body=recordNode();
  row.ownerDocument={...document,body,addEventListener(){},removeEventListener(){}};
  row.cloneNode=()=>assert.fail('A rotation name preview must not copy its row actions');
  row.ondragstart({target:choice,clientX:60,clientY:60,preventDefault(){assert.fail('Empty rotation drag rejected');},
    stopPropagation(){},dataTransfer:{clearData(){},setData(){},setDragImage(){}}});
  const preview=row.parentElement.querySelector('.library-drag-preview');
  assert.equal(preview.textContent,items[0].name);
  assert.equal(preview.hidden,false);
  row.ondragend();
  assert.equal(host.querySelector('.library-drag-preview'),null);
}));

test('Browse never reparents the composer target or creates a second publication footer',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();const home=recordNode(),label=recordNode('label'),target=recordNode('select'),anchor=recordNode('button');label.append(target);home.append(label,anchor);editor.target=target;
  await browser.read(()=>{});assert.deepEqual(home.children,[label,anchor]);assert.equal(host.querySelectorAll('select').length,0);assert.equal(host.querySelector('[data-rotation-publication]'),null);
  browser.clear();assert.deepEqual(home.children,[label,anchor]);
}));

test('Unavailable metadata never presents a successfully empty rotation collection',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();editor.navigation.loaded=false;await assert.rejects(browser.read(()=>{}),/unavailable/);assert.equal(host.querySelector('.rotation-browser-empty'),null);
}));

test('Browse does not disable the composer target after returning to Boards',()=>withRecordDom(async()=>{
  const {browser,editor}=fixture();editor.target=recordNode('select');await browser.read(()=>{});
  editor.rotationsNav.open=false;editor.target.disabled=false;browser.sync();assert.equal(editor.target.disabled,false);
}));
