import test from 'node:test';
import assert from 'node:assert/strict';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,NoteBoardSettings} from '../../custom_components/vestahome/frontend/note-board-settings.js';

test('Note settings require the current authorized revision and never replay an uncertain preference',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const calls=[];
  let active=true,held,mode='read';
  const state=(revision,visible,favorite)=>({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,frame,revision,visible,favorite});
  let hass={connection:{},user:{id:'admin',is_admin:true},callWS:async request=>{
    calls.push(request);
    if(mode==='hold')return new Promise(resolve=>{held=resolve;});
    assert.equal(request.type,'vestahome/board_management');
    if(request.action==='read_workspace')return {note:state(1,true,true)};
    if(mode==='stale')return {...state(2,true,true),committed:false};
    if(mode==='lost')throw new Error('lost reply');
    return {...state(3,false,false),committed:true};
  }};
  const settings=new NoteBoardSettings(()=>hass,()=>active,()=>{});
  await settings.refresh(new Set(['Blank']));
  mode='stale';
  assert.equal(await settings.change('visible'),false);
  assert.equal(settings.snapshot.revision,2);
  mode='commit';
  assert.equal(await settings.change('visible'),true);
  assert.equal(settings.snapshot.favorite,false);
  assert.equal(await settings.change('favorite'),undefined);
  mode='lost';
  assert.equal(await settings.change('visible'),false);
  assert.equal(settings.snapshot,null);
  assert.equal(await settings.change('visible'),undefined);
  assert.deepEqual(calls.slice(1),[
    ...[false,false,true].map((visible,index)=>({
      type:'vestahome/board_management',action:'save',
      settings:JSON.stringify({target:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,revision:index+1,visible}),
    })),
  ]);
  mode='hold';
  const read=settings.refresh(new Set(['Blank']));
  hass={...hass,connection:{}};
  held({note:state(4,true,false)});
  await read;
  assert.equal(settings.snapshot,null);
  active=false;
  await settings.refresh(new Set(['Blank']));
  assert.equal(calls.length,5);
});
import {BoardSettingsClient,boardSettingsSnapshot} from '../../custom_components/vestahome/frontend/board-settings-client.js';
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

const row=(id='board-a',appearance='Black')=>({entry_id:id,name:'Synthetic '+id,virtual:false,available:true,appearance});
const snapshot=(extra={})=>({version:1,revision:'0',preferred_entry_id:null,boards:[row()],...extra});
const managementSnapshot=(extra={})=>({version:2,revision:'0',preferred_entry_id:null,boards:[{...row(),device_id:null,area_id:null,polling:false}],areas:[],baseline:'0'.repeat(64),recovery:null,...extra});
test('Physical Note settings retain their product and reject Degree',()=>{
  const note={...row(),product:'Note'};
  assert.equal(boardSettingsSnapshot(snapshot({boards:[note]})).boards[0].product,'Note');
  assert.throws(()=>boardSettingsSnapshot(snapshot({boards:[{...note,special_bit:'Degree'}]})));
  assert.throws(()=>boardSettingsSnapshot(snapshot({boards:[{...note,virtual:true}]})));
});
const draft=()=>({revision:'0',preferred_entry_id:'board-a',appearances:[{entry_id:'board-a',appearance:'White'}]});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};

test('Management replies retire on the same socket after administrator demotion or actor replacement',async()=>{
  for(const user of [{id:'first',is_admin:false},{id:'second',is_admin:true}]){
    const wait=deferred(),connection={};
    let hass={connection,user:{id:'first',is_admin:true},callWS:()=>wait.promise};
    const client=new BoardSettingsClient(()=>hass);
    const pending=client.read();
    hass={...hass,user};
    wait.resolve({version:2,revision:'0',preferred_entry_id:null,boards:[],areas:[],baseline:'0'.repeat(64),recovery:null});
    await assert.rejects(pending,{code:'board_settings_changed'});
  }
});

test('Every referenced shared Boards label is present in the authenticated label set',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/board-settings-panel.js',import.meta.url),'utf8');
  for(const [,name] of source.matchAll(/UI_LABELS\.([A-Za-z]+)/g))assert.equal(typeof UI_LABELS[name],'string',name);
  assert.equal(UI_LABELS.StartupBoard,'Set as startup default');
});

test('Board-settings replies strictly admit bounded metadata, exact revisions, and nullable legacy appearance',()=>{
  assert.ok(Object.isFrozen(boardSettingsSnapshot(snapshot())));
  assert.ok(Object.isFrozen(boardSettingsSnapshot(snapshot()).boards[0]));
  assert.equal(boardSettingsSnapshot(snapshot({boards:[row('board-a',null)]})).boards[0].appearance,null);
  assert.equal(boardSettingsSnapshot(snapshot({boards:[{...row(),name:'😀'.repeat(256)}]})).boards[0].name.length,512);
  for(const value of [null,[],snapshot({revision:0}),snapshot({revision:'01'}),snapshot({revision:'9223372036854775808'}),snapshot({version:2}),snapshot({api_key:'synthetic'}),snapshot({preferred_entry_id:'../bad'}),snapshot({boards:[row(),row()]}),snapshot({boards:[{...row(),available:1}]}),snapshot({boards:[{...row(),name:'😀'.repeat(257)}]}),snapshot({boards:[row('board-a','white')]})])assert.throws(()=>boardSettingsSnapshot(value));
});

test('Save captures one immutable JSON draft, refuses concurrent work, and never replays after lost reply',async()=>{
  const wait=deferred(),calls=[],hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{calls.push(command);return wait.promise;}},client=new BoardSettingsClient(()=>hass),value=draft();
  const pending=client.save(value);value.appearances[0].appearance='Black';
  assert.equal(JSON.parse(calls[0].settings).appearances[0].appearance,'White');
  await assert.rejects(client.save(draft()));assert.equal(calls.length,1);
  wait.reject(new Error('synthetic private endpoint'));await assert.rejects(pending,/not confirmed/);
  assert.equal(client.uncertain,true);await assert.rejects(client.save(draft()));assert.equal(calls.length,1);
  hass.callWS=async()=>managementSnapshot({revision:'1'});await client.read();assert.equal(client.uncertain,false);
});

test('Malformed success replies and replaced connections cannot falsely clear an unconfirmed Save',async()=>{
  for(const mode of ['invalid','connection','closed']){
    const wait=deferred();let hass={connection:{},user:{id:'admin',is_admin:true},callWS:()=>wait.promise};const client=new BoardSettingsClient(()=>hass),pending=client.save(draft());
    if(mode==='connection')hass={...hass,connection:{}};if(mode==='closed')client.invalidate();
    wait.resolve(mode==='invalid'?managementSnapshot({api_key:'synthetic'}):managementSnapshot({revision:'1'}));await assert.rejects(pending);
    assert.equal(client.uncertain,true);await assert.rejects(client.save(draft()));
  }
});

test('Save refusals are redacted and read-only refresh never writes',async()=>{
  const calls=[],hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{calls.push(command);if(command.action==='save')throw {code:'stale_board_settings',message:'synthetic private detail'};return managementSnapshot();}};
  const client=new BoardSettingsClient(()=>hass);await assert.rejects(client.save(draft()),error=>error.code==='stale_board_settings'&&!error.message.includes('private'));
  assert.equal(client.uncertain,true);await client.read();assert.equal(client.uncertain,false);assert.deepEqual(calls.map(command=>command.action),['save','read']);
  hass.callWS=async()=>{throw {code:'private-key-value'};};await assert.rejects(client.read(),error=>error.code==='settings_unavailable');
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
  value.adopt(boardSettingsSnapshot(snapshot({preferred_entry_id:'removed-board',boards:[{...row('board-a',null),name:'<img src=synthetic>'}, {...row('board-b','Black'),available:false}]})));
  assert.equal(value.inputs.get('board-a').value,'White');assert.equal(value.inputs.get('board-b').value,'Black');
  assert.equal(nodes.get('[data-preferred]').value,'removed-board');assert.equal(nodes.get('[data-board-rows]').children[0].children[0].children[0].textContent,'<img src=synthetic>');
  assert.equal(value.workspace.entryId,'board-a');assert.deepEqual(value.workspace.draft,before);
}));

test('Registry aliases refresh both products in Settings without changing the saved draft',()=>dom(()=>{
  const {value,nodes}=fixture();
  value.client={uncertain:false};
  value.note={snapshot:{visible:true,profile:{appearance:'Black'}}};
  const boards=[row('board-a'),{...row('physical-note'),product:'Note'},row('untouched')];
  value.adopt(boardSettingsSnapshot(snapshot({boards,preferred_entry_id:'board-a'})));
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

test('Note uses the shared startup draft and keeps the reviewed visibility writer',()=>dom(async()=>{
  const {value,nodes}=fixture(),commands=[];
  value.client={uncertain:false,save(){assert.fail('Note must use its own reviewed write.');}};
  value.note={snapshot:{visible:true,favorite:false,bits:Array(45).fill('Blank')},
    async change(field){commands.push(field);return true;}};
  value.adopt(boardSettingsSnapshot(snapshot()));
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
  const [edit,hide,favorite]=retainedNote.children[2].children;
  edit.onclick();
  assert.equal(value.editorDialog.dataset.boardId,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  const [name,color,room]=value.editorDialog.children.find(child=>child.className?.includes('board-details-fields')).children;
  assert.equal(name.dataset.boardField,'name');
  assert.equal(color.dataset.colorOnly,'');
  assert.equal(room.dataset.boardField,'location');
  value.cancelEditor();
  await hide.onclick();
  await favorite.onclick();
  assert.deepEqual(commands,['visible']);
  assert.equal(nodes.get('[data-preferred]').value,'vestahome-virtual-note');
  assert.equal(nodes.get('[data-board-rows]').children[1].children[2].children[2]['aria-pressed'],'true');
}));

test('Playground uses the same card and star draft as a physical board, with cancellable modal appearance edits',()=>dom(()=>{
  const {value,nodes}=fixture();let saves=0;value.client={uncertain:false,save(){saves++;}};
  value.adopt(boardSettingsSnapshot(snapshot({boards:[{...row('virtual','Black'),virtual:true},row('physical','White')]})));
  let rows=nodes.get('[data-board-rows]').children;
  assert.equal(rows[0].className,rows[1].className);assert.equal(rows[0].children[2].children.length,2);assert.equal(rows[1].children[2].children[2].textContent,'Automatic Reads:\noff');
  rows[0].children[2].children[1].onclick();assert.equal(nodes.get('[data-preferred]').value,'virtual');assert.equal(saves,0);
  rows=nodes.get('[data-board-rows]').children;assert.equal(rows[0].children[2].children[1]['aria-pressed'],'true');
  rows[0].children[2].children[0].onclick();assert.equal(value.editing,'virtual');
  value.inputs.get('virtual').value='White';value.cancelEditor();assert.equal(value.inputs.get('virtual').value,'Black');assert.equal(value.editing,null);assert.equal(saves,0);
  rows=nodes.get('[data-board-rows]').children;rows[0].children[2].children[1].onclick();assert.equal(nodes.get('[data-preferred]').value,'');
}));

test('Cancel/close invalidates pending adoption and never calls Save or changes active selection',()=>{
  const {value}=fixture();let invalidated=0;value.client={invalidate(){invalidated++;},save(){assert.fail('Cancel must not Save');}};
  value.snapshot=snapshot();value.inputs.set('board-a',{value:'White'});value.close();
  assert.equal(invalidated,1);assert.equal(value.snapshot,null);assert.equal(value.inputs.size,0);assert.equal(value.workspace.entryId,'board-a');
});

test('Refresh refuses to discard an unsubmitted board draft',async()=>{
  const {value,nodes}=fixture();value.snapshot=boardSettingsSnapshot(snapshot());value.inputs.set('board-a',{value:'White'});nodes.get('[data-preferred]').value='board-a';
  const before=value.snapshot;value.client={uncertain:false,readWorkspace(){assert.fail('Dirty refresh must not issue a read');}};
  await value.open();assert.equal(value.snapshot,before);assert.equal(value.inputs.get('board-a').value,'White');assert.equal(nodes.get('[data-board-refresh]').disabled,true);
  let reads=0;
  value.note={needsRefresh:true,async refresh(){reads++;this.needsRefresh=false;}};
  const input=value.inputs.get('board-a');
  await value.open();
  assert.equal(reads,1);
  assert.equal(value.snapshot,before);
  assert.equal(value.inputs.get('board-a'),input);
  assert.equal(input.value,'White');
});

test('Unknown Save preserves drafts, blocks another Save, and explicit Refresh admits authoritative metadata',async()=>{
  const {value,nodes}=fixture();value.snapshot=boardSettingsSnapshot(snapshot());value.inputs.set('board-a',{value:'White'});nodes.get('[data-preferred]').value='board-a';
  let saves=0;value.client={uncertain:false,async save(){saves++;this.uncertain=true;throw new Error('synthetic');}};
  await value.save();assert.equal(saves,1);assert.equal(nodes.get('[data-board-save]').disabled,true);assert.equal(value.inputs.get('board-a').value,'White');
  await value.save();assert.equal(saves,1);assert.match(nodes.get('[data-board-error]').textContent,/not confirmed/);
  value.client.readWorkspace=async()=>{value.client.uncertain=false;return {boards:boardSettingsSnapshot(snapshot({revision:'1'})),note:null};};
  value.adopt=result=>{value.snapshot=result;};await value.open();assert.equal(value.snapshot.revision,'1');assert.equal(nodes.get('[data-board-save]').disabled,false);assert.equal(saves,1);
});

test('Successful Save captures every appearance and the default while preserving the active board/draft',()=>dom(async()=>{
  const {value,nodes}=fixture(),before=structuredClone(value.workspace.draft);value.snapshot=boardSettingsSnapshot(snapshot({boards:[row('board-a'),row('board-b')]}));
  value.inputs.set('board-a',{value:'White'});value.inputs.set('board-b',{value:'Black'});nodes.get('[data-preferred]').value='board-b';let captured;
  value.client={uncertain:false,async save(draft){captured=structuredClone(draft);return boardSettingsSnapshot(snapshot({revision:'1',preferred_entry_id:'board-b',boards:[row('board-a','White'),row('board-b','Black')]}));}};
  await value.save();assert.deepEqual(captured.appearances,[{entry_id:'board-a',appearance:'White'},{entry_id:'board-b',appearance:'Black'}]);
  assert.equal(value.workspace.entryId,'board-a');assert.deepEqual(value.workspace.draft,before);assert.equal(value.snapshot.preferred_entry_id,'board-b');assert.equal(nodes.get('[data-board-status]').textContent,'');
}));

test('Late read/save replies cannot overwrite a closed Settings draft or display success',async()=>{
  const {value,nodes}=fixture(),wait=deferred();value.client={readWorkspace:()=>wait.promise,invalidate(){}};
  const read=value.open();value.close();value.settings.dialog.open=false;wait.resolve({boards:snapshot({revision:'3'}),note:null});await read;
  assert.equal(value.snapshot,null);assert.equal(nodes.get('[data-board-status]').textContent,'');
});

test('Board Settings opens and refreshes with one combined read per request',async()=>{
  const {value}=fixture(),hold=deferred(),calls=[];
  const note={visible:true};
  value.client={async readWorkspace(){calls.push('boards');if(calls.length===1)await hold.promise;return {boards:snapshot(),note};}};
  value.note={async refresh(_values,reply){calls.push(reply===note?'adopt note':'read note');}};
  value.adopt=result=>{value.snapshot=result;value.inputs.set('board-a',{value:'Black'});};
  const opening=value.open();
  assert.deepEqual(calls,['boards']);
  const refresh=value.open();
  assert.deepEqual(calls,['boards']);
  hold.resolve();
  await Promise.all([opening,refresh]);
  assert.deepEqual(calls,['boards','boards','adopt note']);
  await value.open();
  assert.deepEqual(calls,['boards','boards','adopt note','boards','adopt note']);
  assert.equal(value.busy,false);
  value.client.readWorkspace=async()=>{calls.push('boards failed');throw {code:'settings_busy',message:'synthetic private detail'};};
  await value.open();
  assert.deepEqual(calls.slice(-2),['boards failed','read note']);
  assert.equal(value.q('[data-board-error]').dataset.readFailure,'settings_busy');
  assert.match(value.q('[data-board-error]').textContent,/still running/);
  assert.equal(value.busy,false);
});

test('Note settings select the authorized card after reads and retire delayed focus',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  for(const action of ['stay','leave','move focus','replace connection','demote']){
    const hold=deferred();
    let active=true,focused=0;
    let hass={connection:{},user:{id:'admin',is_admin:true},callWS:request=>{
      assert.deepEqual(request,{type:'vestahome/board_management',action:'read_workspace'});
      return hold.promise;
    }};
    const view={activeElement:{}};
    const card={dataset:{boardId:VIRTUAL_NOTE_WORKSPACE_TARGET_ID},focus(){focused++;}};
    const selected=[];
    const tabs=[];
    const note=new NoteBoardSettings(()=>hass,()=>active,()=>{});
    const panel={
      note,readWork:note.refresh(new Set(['Blank'])),
      q:()=>({children:[card],getRootNode:()=>view}),
      selectBoard:id=>selected.push(id),
      showBoardKind:kind=>tabs.push(kind),
    };
    const navigation=BoardSettingsPanel.prototype.focusNoteCard.call(panel);
    assert.equal(focused,0);
    if(action==='leave')active=false;
    if(action==='move focus')view.activeElement={};
    if(action==='replace connection')hass={...hass,connection:{}};
    if(action==='demote')hass={...hass,user:{...hass.user,is_admin:false}};
    hold.resolve({note:{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,favorite:false,frame}});
    assert.equal(await navigation,action==='stay',action);
    assert.deepEqual(selected,action==='stay'?[VIRTUAL_NOTE_WORKSPACE_TARGET_ID]:[],action);
    assert.equal(focused,action==='stay'?1:0,action);
    assert.deepEqual(tabs,action==='stay'?['virtual']:[],action);
  }
});
