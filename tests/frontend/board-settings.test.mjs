import test from 'node:test';
import assert from 'node:assert/strict';
import {VIRTUAL_NOTE_WORKSPACE_TARGET_ID,VIRTUAL_NOTE_STARTUP_ENTRY_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {BoardSettingsClient,boardManagementSnapshot,boardWorkspaceSnapshot} from '../../custom_components/vestahome/frontend/board-settings-client.js';
import {BoardSettingsPanel} from '../../custom_components/vestahome/frontend/board-settings-panel.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {readFileSync} from 'node:fs';

test('Settings overlays the crossed-out eye only for confirmed hidden previews',()=>{
  const prior=globalThis.document;
  globalThis.document={createElement:()=>({})};
  try{
    const overlays=[],visual={dataset:{},append:overlay=>overlays.push(overlay)};
    BoardSettingsPanel.prototype.markHiddenPreview(visual,true);
    BoardSettingsPanel.prototype.markHiddenPreview(visual,undefined);
    assert.equal(overlays.length,0);
    BoardSettingsPanel.prototype.markHiddenPreview(visual,false);
    assert.equal(visual.dataset.hiddenPreview,'true');
    assert.equal(overlays[0].className,'settings-hidden-board-mark');
    assert.match(overlays[0].innerHTML,/data-action-icon="eyeOff".*aria-hidden="true"/);
  }finally{globalThis.document=prior;}
});

const row=(id='board-a',appearance='Black')=>({entry_id:id,name:'Synthetic '+id,virtual:false,available:true,appearance,
  device_id:'device-'+id,area_id:null,polling:false,origin:'http://synthetic.invalid'});
const snapshot=(extra={})=>({version:2,revision:'0',preferred_entry_id:null,boards:[row()],areas:[],baseline:'0'.repeat(64),recovery:null,...extra});
const virtualNote=(extra={})=>({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,device_id:'device-note',revision:2,visible:true,profile:{appearance:'Black',area_id:null},...extra});

test('Virtual editors rename only the reviewed device and verify the returned name',()=>dom(async()=>{
  for(const index of [0,1]){
    const {value,nodes}=fixture();
    const flagship={...row(),name:'Family room',virtual:true};
    const workspace={boards:snapshot({boards:[flagship]}),note:virtualNote({profile:{appearance:'Black',area_id:null,name:'Office'}})};
    const after=structuredClone(workspace),calls=[];
    (index?after.note.profile:after.boards.boards[0]).name='New name';
    const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{calls.push(command);return calls.length===1?after:workspace;}};
    value.client=new BoardSettingsClient(()=>hass);
    value.adopt(boardWorkspaceSnapshot(workspace));
    nodes.get('[data-board-rows]').children[index].children[2].children[0].onclick();
    const board=value.snapshot.boards[index],input=value.fields.get(board.entry_id).name;
    assert.equal(input.readOnly,false);
    assert.equal(input.value,index?'Office':'Family room');
    input.value='New name';
    const plan=value.prepareSave(),result=await plan.send();
    assert.deepEqual(result.boards.map(row=>row.name),index?['Family room','New name']:['New name','Office']);
    assert.equal(JSON.parse(calls[0].settings).profile.name,'New name');
    assert.equal(result.boards[index].device_id,board.device_id);
    await assert.rejects(plan.send(),{code:'board_settings_changed'});
  }
}));

test('Hiding either virtual startup target accepts the single matching confirmation',async()=>{
  for(const virtual of ['Flagship','Note']){
    const flagship={...row(),virtual:true};delete flagship.origin;
    const before=boardWorkspaceSnapshot({boards:snapshot({boards:[flagship],preferred_entry_id:
      virtual==='Flagship'?flagship.entry_id:VIRTUAL_NOTE_STARTUP_ENTRY_ID}),note:virtualNote()});
    const calls=[],hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{
      calls.push(command);
      return {boards:snapshot({revision:'1',boards:[{...flagship,visible:virtual!=='Flagship'}]}),
        note:virtualNote({revision:virtual==='Note'?3:2,visible:virtual!=='Note'})};
    }};
    const client=new BoardSettingsClient(()=>hass),target=before.boards[virtual==='Flagship'?0:1];
    const after=await client.saveTarget(before,target,{visible:false});
    assert.equal(after.boards.find(board=>board.entry_id===target.entry_id).visible,false);
    assert.equal(after.preferred_entry_id,null);
    assert.equal(client.uncertain,false);
    assert.equal(calls.length,1);
  }
});

test('A single Board Settings workspace admits only exact metadata for the fixed virtual target',()=>{
  const boards=snapshot(),note=virtualNote();
  const result=boardWorkspaceSnapshot({boards,note});
  assert.equal(result.boards.length,2);
  assert.equal(result.boards[1].target_revision,2);
  assert.ok(Object.isFrozen(result.boards[1]));
  for(const change of [{target_id:'elsewhere'},{revision:-1},{visible:1},{frame:{}},{favorite:true},
    {device_id:'../bad'},{device_id:null,profile:{appearance:'Black',area_id:'office'}},
    {profile:{appearance:'Yellow',area_id:null}},{profile:{appearance:'Black',area_id:'../bad'}}])
    assert.throws(()=>boardWorkspaceSnapshot({boards,note:{...note,...change}}));
  assert.throws(()=>boardWorkspaceSnapshot({boards:{...boards,preferred_entry_id:VIRTUAL_NOTE_STARTUP_ENTRY_ID},note:virtualNote({visible:false})}));
});

test('A stale target revision or changed administrator blocks adoption and retry until a fresh workspace read',async()=>{
  for(const mode of ['stale','demote','replace','switch']){
    const calls=[],held=deferred(),before=boardWorkspaceSnapshot({boards:snapshot(),note:virtualNote()});
    let hass={connection:{},user:{id:'admin',is_admin:true},callWS:command=>{calls.push(command);return held.promise;}};
    const client=new BoardSettingsClient(()=>hass),target=before.boards[1];
    const saving=client.saveTarget(before,target,{visible:false});
    if(mode==='demote')hass={...hass,user:{...hass.user,is_admin:false}};
    if(mode==='replace')hass={...hass,connection:{}};
    if(mode==='switch')hass={...hass,user:{...hass.user,id:'peer'}};
    held.resolve({boards:snapshot(),note:virtualNote({visible:false,revision:mode==='stale'?4:3})});
    await assert.rejects(saving,{code:'board_settings_changed'});
    assert.equal(client.uncertain,true);
    await assert.rejects(client.saveTarget(before,target,{visible:false}));
    assert.equal(calls.length,1);
  }
});

test('Physical Note settings retain their product and reject Degree',()=>{
  const note={...row(),product:'Note'};
  assert.equal(boardManagementSnapshot(snapshot({boards:[note]})).boards[0].product,'Note');
  assert.throws(()=>boardManagementSnapshot(snapshot({boards:[{...note,special_bit:'Degree'}]})));
  assert.throws(()=>boardManagementSnapshot(snapshot({boards:[{...note,virtual:true}]})));
});
const draft=()=>({revision:'0',preferred_entry_id:'board-a',appearances:[{entry_id:'board-a',appearance:'White'}]});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};

test('Management replies retire on the same socket after administrator demotion or actor replacement',async()=>{
  for(const user of [{id:'first',is_admin:false},{id:'second',is_admin:true}]){
    const wait=deferred(),connection={};
    let hass={connection,user:{id:'first',is_admin:true},callWS:()=>wait.promise};
    const client=new BoardSettingsClient(()=>hass);
    const pending=client.readWorkspace();
    hass={...hass,user};
    wait.resolve({boards:snapshot(),note:virtualNote()});
    await assert.rejects(pending,{code:'board_settings_changed'});
  }
});

test('Every referenced shared Boards label is present in the authenticated label set',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/board-settings-panel.js',import.meta.url),'utf8');
  for(const [,name] of source.matchAll(/UI_LABELS\.([A-Za-z]+)/g))assert.equal(typeof UI_LABELS[name],'string',name);
  assert.equal(UI_LABELS.StartupBoard,'Set as startup default');
});

test('Board-settings replies strictly admit bounded metadata, exact revisions, and nullable legacy appearance',()=>{
  assert.ok(Object.isFrozen(boardManagementSnapshot(snapshot())));
  assert.ok(Object.isFrozen(boardManagementSnapshot(snapshot()).boards[0]));
  assert.equal(boardManagementSnapshot(snapshot({boards:[row('board-a',null)]})).boards[0].appearance,null);
  assert.equal(boardManagementSnapshot(snapshot({boards:[{...row(),name:'😀'.repeat(256)}]})).boards[0].name.length,512);
  for(const value of [null,[],snapshot({revision:0}),snapshot({revision:'01'}),snapshot({revision:'9223372036854775808'}),snapshot({version:1}),snapshot({api_key:'synthetic'}),snapshot({preferred_entry_id:'../bad'}),snapshot({boards:[row(),row()]}),snapshot({boards:[{...row(),available:1}]}),snapshot({boards:[{...row(),name:'😀'.repeat(257)}]}),snapshot({boards:[row('board-a','white')]})])assert.throws(()=>boardManagementSnapshot(value));
});

test('Save captures one immutable JSON draft, refuses concurrent work, and never replays after lost reply',async()=>{
  const wait=deferred(),calls=[],hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{calls.push(command);return wait.promise;}},client=new BoardSettingsClient(()=>hass),value=draft();
  const pending=client.save(value);value.appearances[0].appearance='Black';
  assert.equal(JSON.parse(calls[0].settings).appearances[0].appearance,'White');
  await assert.rejects(client.save(draft()));assert.equal(calls.length,1);
  wait.reject(new Error('synthetic private endpoint'));await assert.rejects(pending,/not confirmed/);
  assert.equal(client.uncertain,true);await assert.rejects(client.save(draft()));assert.equal(calls.length,1);
  hass.callWS=async()=>({boards:snapshot({revision:'1'}),note:null});await client.readWorkspace();assert.equal(client.uncertain,false);
});

test('Malformed success replies and replaced connections cannot falsely clear an unconfirmed Save',async()=>{
  for(const mode of ['invalid','connection','closed']){
    const wait=deferred();let hass={connection:{},user:{id:'admin',is_admin:true},callWS:()=>wait.promise};const client=new BoardSettingsClient(()=>hass),pending=client.save(draft());
    if(mode==='connection')hass={...hass,connection:{}};if(mode==='closed')client.invalidate();
    wait.resolve(mode==='invalid'?snapshot({api_key:'synthetic'}):snapshot({revision:'1'}));await assert.rejects(pending);
    assert.equal(client.uncertain,true);await assert.rejects(client.save(draft()));
  }
});

test('Save refusals are redacted and read-only refresh never writes',async()=>{
  const calls=[],hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{calls.push(command);if(command.action==='save')throw {code:'stale_board_settings',message:'synthetic private detail'};return {boards:snapshot(),note:null};}};
  const client=new BoardSettingsClient(()=>hass);await assert.rejects(client.save(draft()),error=>error.code==='stale_board_settings'&&!error.message.includes('private'));
  assert.equal(client.uncertain,true);await client.readWorkspace();assert.equal(client.uncertain,false);assert.deepEqual(calls.map(command=>command.action),['save','read_workspace']);
  hass.callWS=async()=>{throw {code:'private-key-value'};};await assert.rejects(client.readWorkspace(),error=>error.code==='settings_unavailable');
});

function fixture(){
  const nodes=new Map();for(const selector of ['[data-board-rows]','[data-preferred]','[data-board-error]','[data-board-status]','[data-board-save]','[data-board-refresh]','[data-board-missing-default]'])nodes.set(selector,{textContent:'',value:'',children:[],dataset:{},
    replaceChildren(...children){this.children=children;for(const child of children)child.remove=()=>this.children.splice(this.children.indexOf(child),1);},
    insertBefore(child,before){
      const previous=this.children.indexOf(child);
      if(previous!==-1)this.children.splice(previous,1);
      this.children.splice(before===null?this.children.length:this.children.indexOf(before),0,child);
      child.remove=()=>this.children.splice(this.children.indexOf(child),1);
      child.replaceWith=next=>{this.insertBefore(next,child);child.remove();};
    },
    querySelector(){return null;}});
  const value=Object.create(BoardSettingsPanel.prototype);value.generation=0;value.busy=false;value.snapshot=null;value.inputs=new Map();value.q=selector=>nodes.get(selector);
  value.host={append(){},querySelectorAll:()=>[]};
  value.metadata={async synchronize(){},close(){}};
  value.workspace={isConnected:true,hass:{connection:{}},entryId:'board-a',draft:{cells:['A']},capabilities:{display:{}},libraryPanel:{renderer(){}},update(){},renderPreview(){},applyBoardAppearance(){},stopPreview(){},stopCurrentMotion(){},startCurrentMotion(){}};
  value.settings={dialog:{open:true},pageName:'boards',current:{finish:'White'}};return {value,nodes};
}

test('Settings uses the actual native area icon instead of inferring Kitchen artwork from its name',()=>dom(()=>{
  const {value,nodes}=fixture();value.client={uncertain:false};
  value.snapshot=snapshot({areas:[{area_id:'kitchen',name:'Kitchen'}],boards:[{...row(),area_id:'kitchen'}]});
  value.inputs.set('board-a',{value:'Black'});value.workspace.hass.areas={kitchen:{name:'Kitchen',icon:'mdi:countertop-outline'}};
  value.thumbnail=()=>document.createElement('div');value.draw();
  const card=nodes.get('[data-board-rows]').children[0],location=card.children[0].children[1];
  assert.equal(location.children[0].icon,'mdi:countertop-outline');assert.equal(location.children[1].textContent,'Kitchen');
}));
function dom(callback){
  const saved=new Map(['document','Option'].map(name=>[name,Object.getOwnPropertyDescriptor(globalThis,name)]));
  const node=()=>({children:[],dataset:{},classList:{add(){}},append(...children){this.children.push(...children);},insertBefore(child,before){this.children.splice(this.children.indexOf(before),0,child);},setAttribute(name,value){this[name]=value;},getAttribute(name){return this[name]??null;},removeAttribute(name){delete this[name];},addEventListener(){},querySelector(){return null;},querySelectorAll(){return [];},showModal(){this.open=true;},close(){this.open=false;},remove(){},focus(){}});
  globalThis.document={createElement:()=>({...node(),replaceChildren(...children){this.children=[...children];}})};globalThis.Option=class{constructor(text,value){this.textContent=text;this.value=value;}};
  const restore=()=>{for(const [name,descriptor] of saved){if(descriptor)Object.defineProperty(globalThis,name,descriptor);else delete globalThis[name];}};
  try{const result=callback();if(result?.then)return result.finally(restore);restore();return result;}catch(error){restore();throw error;}
}

test('Boards render names as text, keep each appearance, and retain unavailable defaults without publishing',()=>dom(()=>{
  const {value,nodes}=fixture(),before=structuredClone(value.workspace.draft);value.client={uncertain:false};
  value.adopt(boardManagementSnapshot(snapshot({preferred_entry_id:'removed-board',boards:[{...row('board-a',null),name:'<img src=synthetic>'}, {...row('board-b','Black'),available:false}]})));
  assert.equal(value.inputs.get('board-a').value,'White');assert.equal(value.inputs.get('board-b').value,'Black');
  assert.equal(nodes.get('[data-preferred]').value,'removed-board');assert.equal(nodes.get('[data-board-rows]').children[0].children[0].children[0].textContent,'<img src=synthetic>');
  assert.equal(value.workspace.entryId,'board-a');assert.deepEqual(value.workspace.draft,before);
}));

test('Registry aliases refresh both products in Settings without changing the saved draft',()=>dom(()=>{
  const {value,nodes}=fixture();
  value.client={uncertain:false};
  const boards=[row('board-a'),{...row('physical-note'),product:'Note'},row('untouched')]
    .map(board=>({...board,polling:false,device_id:null,area_id:null}));
  value.adopt(boardWorkspaceSnapshot({boards:snapshot({boards,preferred_entry_id:'board-a'}),note:virtualNote()}));
  const rows=nodes.get('[data-board-rows]'),preferred=nodes.get('[data-preferred]'),untouched=rows.children[2];
  assert.equal(value.dirty(),false);
  const ids=['board-a','physical-note',VIRTUAL_NOTE_WORKSPACE_TARGET_ID];
  value.workspace.hass.devices=Object.fromEntries(ids.map((entry,index)=>[
    entry,{identifiers:[['vestahome',entry]],name_by_user:'Native '+index},
  ]));
  value.syncNativeLabels();
  assert.deepEqual(rows.children.map(card=>card.children[0].children[0].textContent),
    ['Native 0','Native 1','Synthetic untouched','Native 2']);
  assert.equal(rows.children[2],untouched);
  assert.equal(preferred.children.find(option=>option.value==='board-a').textContent,'Native 0');
  assert.equal(preferred.value,'board-a');
  assert.equal(value.snapshot.boards[0].name,boards[0].name);
  assert.equal(value.dirty(),false);
}));

test('Physical Settings shows the shared empty state only when no physical board is configured',()=>dom(()=>{
  const {value,nodes}=fixture();value.client={uncertain:false};
  const panels=nodes.get('[data-board-rows]'),virtual={...row(),virtual:true,device_id:'device'};
  value.adopt(boardWorkspaceSnapshot({boards:snapshot({boards:[virtual]}),note:virtualNote()}));
  const empty=panels.children.find(item=>item.dataset.noBoardCards!==undefined);
  assert.equal(empty.textContent,'no physical Vestaboards configured yet');
  assert.equal(empty.hidden,false);
  value.showBoardKind('virtual');assert.equal(empty.hidden,true);
  value.showBoardKind('physical');assert.equal(empty.hidden,false);
  value.adopt(boardManagementSnapshot(snapshot({boards:[{...row(),visible:false}]})));
  assert.equal(panels.children.some(item=>item.dataset.noBoardCards!==undefined),false);
}));

test('Both virtual boards retain their card, editor and startup draft without a dedicated preference writer',()=>dom(async()=>{
  const {value,nodes}=fixture();
  value.client={uncertain:false};
  const boards=snapshot({boards:[{...row(),virtual:true,device_id:'device',area_id:null,polling:false}]});
  value.adopt(boardWorkspaceSnapshot({boards,note:virtualNote()}));
  const [flagship,note]=nodes.get('[data-board-rows]').children;
  value.draw();
  assert.equal(nodes.get('[data-board-rows]').children[0],flagship);
  const initialNote=nodes.get('[data-board-rows]').children[1];
  assert.equal(note.dataset.boardId,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.equal(note.className,flagship.className);
  assert.deepEqual(note.children.map(child=>child.className),flagship.children.map(child=>child.className));
  assert.equal(note.children[1].getAttribute('data-note-preview-frame'),'');
  assert.equal(note.children[1].children.length,45);
  value.selectBoard(VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  value.draw();
  const [redrawnFlagship,retainedNote]=nodes.get('[data-board-rows]').children;
  assert.equal(redrawnFlagship,flagship);
  assert.equal(retainedNote,initialNote);
  assert.equal(retainedNote.dataset.selected,'true');
  const [edit,,favorite]=retainedNote.children[2].children;
  edit.onclick();
  assert.equal(value.editorDialog.dataset.boardId,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  const [name,color,room]=value.editorDialog.children.find(child=>child.className?.includes('board-details-fields')).children;
  assert.equal(name.dataset.boardField,'name');
  assert.equal(color.dataset.colorOnly,'');
  assert.equal(room.dataset.boardField,'location');
  value.cancelEditor();
  await favorite.onclick();
  assert.equal(nodes.get('[data-preferred]').value,'');
  await nodes.get('[data-board-rows]').children[1].children[2].children[2].onclick();
  assert.equal(nodes.get('[data-preferred]').value,'vestahome-virtual-note');
  assert.equal(nodes.get('[data-board-rows]').children[1].children[2].children[2]['aria-pressed'],'true');
}));

test('Playground uses the same card and star draft as a physical board, with cancellable modal appearance edits',()=>dom(()=>{
  const {value,nodes}=fixture();let saves=0;value.client={uncertain:false,save(){saves++;}};
  value.adopt(boardManagementSnapshot(snapshot({boards:[{...row('virtual','Black'),virtual:true},row('physical','White')]})));
  let rows=nodes.get('[data-board-rows]').children;
  assert.equal(rows[0].className,rows[1].className);assert.equal(rows[0].children[2].children.length,3);assert.equal(rows[1].children[2].children.at(-1).textContent,'Automatic Reads:\noff');
  rows[0].children[2].children[2].onclick();assert.equal(nodes.get('[data-preferred]').value,'virtual');assert.equal(saves,0);
  rows=nodes.get('[data-board-rows]').children;assert.equal(rows[0].children[2].children[2]['aria-pressed'],'true');
  rows[0].children[2].children[0].onclick();assert.equal(value.editing,'virtual');
  value.inputs.get('virtual').value='White';value.cancelEditor();assert.equal(value.inputs.get('virtual').value,'Black');assert.equal(value.editing,null);assert.equal(saves,0);
  rows=nodes.get('[data-board-rows]').children;rows[0].children[2].children[2].onclick();assert.equal(nodes.get('[data-preferred]').value,'');
}));

test('Cancel/close invalidates pending adoption and never calls Save or changes active selection',()=>{
  const {value}=fixture();let invalidated=0;value.client={invalidate(){invalidated++;},save(){assert.fail('Cancel must not Save');}};
  value.snapshot=snapshot();value.inputs.set('board-a',{value:'White'});value.close();
  assert.equal(invalidated,1);assert.equal(value.snapshot,null);assert.equal(value.inputs.size,0);assert.equal(value.workspace.entryId,'board-a');
});

test('Refresh refuses to discard an unsubmitted board draft',async()=>{
  const {value,nodes}=fixture();value.snapshot=boardManagementSnapshot(snapshot());value.inputs.set('board-a',{value:'White'});nodes.get('[data-preferred]').value='board-a';
  const before=value.snapshot;value.client={uncertain:false,readWorkspace(){assert.fail('Dirty refresh must not issue a read');}};
  await value.open();assert.equal(value.snapshot,before);assert.equal(value.inputs.get('board-a').value,'White');assert.equal(nodes.get('[data-board-refresh]').disabled,true);
  const input=value.inputs.get('board-a');
  await value.open();
  assert.equal(value.snapshot,before);
  assert.equal(value.inputs.get('board-a'),input);
  assert.equal(input.value,'White');
});

test('Unknown Save preserves drafts, blocks another Save, and explicit Refresh admits authoritative metadata',()=>dom(async()=>{
  const {value,nodes}=fixture();value.client={uncertain:false};value.adopt(boardManagementSnapshot(snapshot()));value.inputs.get('board-a').value='White';nodes.get('[data-preferred]').value='board-a';
  let saves=0;value.client={uncertain:false,async save(){saves++;this.uncertain=true;throw new Error('synthetic');}};
  await value.save();assert.equal(saves,1);assert.equal(nodes.get('[data-board-save]').disabled,true);assert.equal(value.inputs.get('board-a').value,'White');
  await value.save();assert.equal(saves,1);assert.match(nodes.get('[data-board-error]').textContent,/not confirmed/);
  value.client.readWorkspace=async()=>{value.client.uncertain=false;return boardManagementSnapshot(snapshot({revision:'1'}));};
  await value.open();assert.equal(value.snapshot.revision,'1');assert.equal(nodes.get('[data-board-save]').disabled,false);assert.equal(saves,1);
}));

test('Successful Save captures every appearance and the default while preserving the active board/draft',()=>dom(async()=>{
  const {value,nodes}=fixture(),before=structuredClone(value.workspace.draft);value.client={uncertain:false};value.adopt(boardManagementSnapshot(snapshot({boards:[row('board-a'),row('board-b')]})));
  value.inputs.get('board-a').value='White';nodes.get('[data-preferred]').value='board-b';let captured;
  const saved=snapshot({revision:'1',preferred_entry_id:'board-b',boards:[row('board-a','White'),row('board-b','Black')]});
  value.workspace.capabilities.boards=[];
  value.client={uncertain:false,async save(draft){captured=structuredClone(draft);return boardManagementSnapshot(saved);},
    async readWorkspace(){return boardManagementSnapshot({...saved,boards:[{...saved.boards[0],publication_mode:'connected',shared_board:'new-binding'},saved.boards[1]]});}};
  await value.save();assert.deepEqual(captured.appearances,[{entry_id:'board-a',appearance:'White'},{entry_id:'board-b',appearance:'Black'}]);
  assert.equal(value.workspace.capabilities.boards[0].shared_board,'new-binding');
  assert.equal(value.workspace.entryId,'board-a');assert.deepEqual(value.workspace.draft,before);assert.equal(value.snapshot.preferred_entry_id,'board-b');assert.equal(nodes.get('[data-board-status]').textContent,'');
}));

test('Late read/save replies cannot overwrite a closed Settings draft or display success',async()=>{
  const {value,nodes}=fixture(),wait=deferred();value.client={readWorkspace:()=>wait.promise,invalidate(){}};
  const read=value.open();value.close();value.settings.dialog.open=false;wait.resolve(snapshot({revision:'3'}));await read;
  assert.equal(value.snapshot,null);assert.equal(nodes.get('[data-board-status]').textContent,'');
});

test('Board Settings opens and refreshes with one combined read per request',async()=>{
  const {value}=fixture(),hold=deferred(),calls=[];
  const reply=boardWorkspaceSnapshot({boards:snapshot(),note:virtualNote()});
  value.client={async readWorkspace(){calls.push('boards');if(calls.length===1)await hold.promise;return reply;}};
  value.adopt=result=>{value.snapshot=result;for(const row of result.boards)value.inputs.set(row.entry_id,{value:'Black'});};
  const opening=value.open();
  assert.deepEqual(calls,['boards']);
  const refresh=value.open();
  assert.deepEqual(calls,['boards']);
  hold.resolve();
  await Promise.all([opening,refresh]);
  assert.deepEqual(calls,['boards','boards']);
  assert.equal(value.snapshot,reply);
  await value.open();
  assert.deepEqual(calls,['boards','boards','boards']);
  assert.equal(value.busy,false);
  value.client.readWorkspace=async()=>{calls.push('boards failed');throw {code:'settings_busy',message:'synthetic private detail'};};
  await value.open();
  assert.deepEqual(calls,['boards','boards','boards','boards failed']);
  assert.equal(value.q('[data-board-error]').dataset.readFailure,'settings_busy');
  assert.match(value.q('[data-board-error]').textContent,/still running/);
  assert.equal(value.busy,false);
});

test('Note settings select the authorized card after reads and retire delayed focus',async()=>{
  for(const action of ['stay','leave','move focus','replace connection','demote']){
    const hold=deferred();
    let focused=0;
    let hass={connection:{},user:{id:'admin',is_admin:true},callWS:request=>{
      assert.deepEqual(request,{type:'vestahome/board_management',action:'read_workspace'});
      return hold.promise;
    }};
    const view={activeElement:{}};
    const card={dataset:{boardId:VIRTUAL_NOTE_WORKSPACE_TARGET_ID},focus(){focused++;}};
    const selected=[];
    const tabs=[];
    const client=new BoardSettingsClient(()=>hass);
    const panel={
      workspace:{get hass(){return hass;},isConnected:true},
      settings:{dialog:{open:true},pageName:'boards'},
      readWork:client.readWorkspace().then(value=>panel.snapshot=value).catch(()=>{}),
      q:()=>({children:[card],getRootNode:()=>view}),
      selectBoard:id=>selected.push(id),
      showBoardKind:kind=>tabs.push(kind),
    };
    const navigation=BoardSettingsPanel.prototype.focusNoteCard.call(panel);
    assert.equal(focused,0);
    if(action==='leave')panel.settings.pageName='home';
    if(action==='move focus')view.activeElement={};
    if(action==='replace connection')hass={...hass,connection:{}};
    if(action==='demote')hass={...hass,user:{...hass.user,is_admin:false}};
    hold.resolve({boards:snapshot(),note:virtualNote()});
    assert.equal(await navigation,action==='stay',action);
    assert.deepEqual(selected,action==='stay'?[VIRTUAL_NOTE_WORKSPACE_TARGET_ID]:[],action);
    assert.equal(focused,action==='stay'?1:0,action);
    assert.deepEqual(tabs,action==='stay'?['virtual']:[],action);
  }
});
