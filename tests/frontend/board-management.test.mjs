import test from 'node:test';
import assert from 'node:assert/strict';
import {boardManagementSnapshot,boardWorkspaceSnapshot,BoardSettingsClient} from '../../custom_components/vestahome/frontend/board-settings-client.js';
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {BoardSettingsPanel,boardIdentityPreview} from '../../custom_components/vestahome/frontend/board-settings-panel.js';
import {BoardNativeActions} from '../../custom_components/vestahome/frontend/board-native-actions.js';
import {NativeRoomRefresh} from '../../custom_components/vestahome/frontend/native-room-refresh.js';
import {BOARD_TEXT as T} from '../../custom_components/vestahome/frontend/board-management-text.js';
import {UI_LABELS as P} from '../../custom_components/vestahome/frontend/shared-labels.js';
import {configurationFile} from '../../custom_components/vestahome/frontend/board-configuration-file.js';

const row=(virtual=false)=>({entry_id:virtual?'playground':'physical',name:virtual?'Playground Assistant':'Physical',virtual,device_id:virtual?'device-p':'device-a',area_id:null,polling:!virtual,available:true,appearance:'Black'});
const snapshot=(extra={})=>({version:2,revision:'0',baseline:'a'.repeat(64),preferred_entry_id:null,boards:[row(),row(true)],areas:[{area_id:'living',name:'Living room'}],recovery:null,...extra});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};

test('Settings board previews center only the name and mark overflow',()=>{
  const glyphs=Object.fromEntries([...'ABCDEFGHIJKLMNOPQRSTUVWXYZ: .?'].map(character=>[character,character===' '?'Blank':character]));
  const bits=boardIdentityPreview('Kitchen board',glyphs);assert.equal(bits.length,132);
  assert.equal(bits.slice(48,61).join(''),'KITCHENBlankBOARD');assert.ok(bits.slice(66).every(bit=>bit==='Blank'));
  const long=boardIdentityPreview('A'.repeat(200),glyphs);assert.equal(long.length,132);assert.deepEqual(long.slice(-3),['.','.','.']);
  const note=boardIdentityPreview('Desk Note',glyphs,'Note');
  assert.equal(note.length,45);
  assert.equal(note.slice(18,27).join(''),'DESKBlankNOTE');
  assert.ok(note.slice(30).every(bit=>bit==='Blank'));
});
class Element {
  constructor(tag='div'){this.tagName=tag;this.children=[];this.dataset={};this.classList={add(){}};this.value='';this.textContent='';this.open=false;}
  append(...nodes){for(const node of nodes){if(node.parent)node.parent.children=node.parent.children.filter(child=>child!==node);node.parent=this;this.children.push(node);}}
  insertBefore(node,before){if(node.parent)node.parent.children=node.parent.children.filter(child=>child!==node);node.parent=this;const index=this.children.indexOf(before);this.children.splice(index<0?this.children.length:index,0,node);}
  before(node){this.parent.insertBefore(node,this);}
  after(node){const index=this.parent.children.indexOf(this);this.parent.insertBefore(node,this.parent.children[index+1]||null);}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(name,value){this[name]=value;}
  getAttribute(name){return this[name]??null;}
  removeAttribute(name){delete this[name];}
  querySelector(){return null;}
  querySelectorAll(selector){const all=this.children.flatMap(child=>[child,...child.querySelectorAll('*')]);return selector==='*'?all:all.filter(child=>child.tagName===selector);}
  addEventListener(event,handler){((this.handlers??={})[event]??=[]).push(handler);}
  removeEventListener(event,handler){if(this.handlers?.[event])this.handlers[event]=this.handlers[event].filter(value=>value!==handler);}
  emit(event){for(const handler of this.handlers?.[event]||[])handler({target:this});}
  dispatchEvent(event){this.emit(event.type);}
  showModal(){this.open=true;}
  close(){this.open=false;this.onclose?.();}
  remove(){this.removed=true;if(this.parent)this.parent.children=this.parent.children.filter(child=>child!==this);}
  focus(){this.focused=true;}
  click(){this.clicked=true;}
  reportValidity(){return true;}
  requestSubmit(){this.onsubmit?.({preventDefault(){}});}
}
async function dom(callback){
  const saved=new Map(['document','Option'].map(key=>[key,Object.getOwnPropertyDescriptor(globalThis,key)]));
  globalThis.document={createElement:tag=>new Element(tag)};globalThis.Option=class extends Element {constructor(text,value){super('option');this.textContent=text;this.value=value;}};
  try{return await callback();}finally{for(const [key,descriptor] of saved)if(descriptor)Object.defineProperty(globalThis,key,descriptor);else delete globalThis[key];}
}
function fixture(){
  const panel=Object.create(BoardSettingsPanel.prototype),nodes=new Map();
  for(const name of ['rows','recovery','error','status','save','refresh','missing-default','add'])nodes.set(`[data-board-${name}]`,new Element());
  nodes.set('[data-preferred]',new Element('select'));
  Object.assign(panel,{generation:0,busy:false,inputs:new Map(),fields:new Map(),client:{uncertain:false},settings:{dialog:{open:true},pageName:'boards',current:{finish:'Black'}},host:new Element(),q:key=>nodes.get(key)});
  panel.workspace={retireSelectedBoard(){this.entryId=null;},isConnected:true,hass:{connection:{}},entryId:'physical',draft:{cells:['A']},capabilities:{display:{},boards:[]},shadowRoot:new Element(),libraryPanel:{renderer(){}},update(){},renderPreview(){},applyBoardAppearance(){},stopPreview(){},stopCurrentMotion(){},startCurrentMotion(){}};
  panel.native=new BoardNativeActions(panel);return {panel,nodes};
}

const noteMetadata=(extra={})=>({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,device_id:'device-note',revision:0,visible:true,profile:{area_id:null,appearance:'Black'},...extra});

test('Playground Assistant Note Settings renders its title without the room or published frame',()=>dom(()=>{
  const {panel,nodes}=fixture();
  panel.workspace.capabilities.glyphs=Object.fromEntries([...'ABCDEFGHIJKLMNOPQRSTUVWXYZ: .?'].map(letter=>[letter,letter===' '?'Blank':letter]));
  panel.workspace.capabilities.display=panel.workspace.capabilities.glyphs;
  panel.adopt(boardWorkspaceSnapshot({boards:snapshot({areas:[{area_id:'office',name:'Office'}]}),
    note:noteMetadata({profile:{area_id:'office',appearance:'White'}})}));
  const preview=nodes.get('[data-board-rows]').children.at(-1).children[1];
  const lines=Array.from({length:3},(_,row)=>preview.children.slice(row*15,row*15+15).map(cell=>cell.textContent||' ').join('').trim());
  assert.equal(preview.dataset.finish,'White');
  assert.equal(preview.children.length,45);
  assert.deepEqual(lines,['PLAYGROUND','ASSISTANT NOTE','']);
}));

test('Combined codec freezes native metadata, Areas and recovery; unknown or malformed authority is refused',()=>{
  const good=boardManagementSnapshot(snapshot());assert.ok(Object.isFrozen(good.boards[0]));assert.ok(Object.isFrozen(good.areas[0]));
  const requested={preferred_entry_id:'physical',boards:[Object.fromEntries(Object.entries(row()).filter(([key])=>key!=='available'))]};
  assert.ok(Object.isFrozen(boardManagementSnapshot(snapshot({recovery:{can_finish:true,requested}})).recovery.requested.boards));
  for(const value of [snapshot({baseline:'x'}),snapshot({api_key:'private'}),snapshot({areas:[{area_id:'living',name:'A',extra:1}]}),snapshot({boards:[{...row(),polling:1}]}),snapshot({boards:[{...row(),device_id:null,area_id:'living'}]}),snapshot({boards:[{...row(),api_key:'private'}]}),snapshot({recovery:{can_finish:'yes',requested}}),snapshot({recovery:{can_finish:true,requested:{...requested,boards:[...requested.boards,...requested.boards]}}})])assert.throws(()=>boardManagementSnapshot(value));
});

test('Combined client routes only management commands and recovery requires an explicit recorded baseline',async()=>{
  const pending=snapshot({baseline:'b'.repeat(64),recovery:{can_finish:false,requested:{preferred_entry_id:null,boards:[]}}});
  const calls=[],hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{
    calls.push(command);
    if(command.action==='read_workspace')return {boards:snapshot(),note:noteMetadata()};
    return command.action==='save'?pending:snapshot();
  }},client=new BoardSettingsClient(()=>hass);
  await client.readWorkspace();await client.save({baseline:'a'.repeat(64)});await client.recover('b'.repeat(64),true);
  assert.deepEqual(calls.map(call=>[call.type,call.action]),[['vestahome/board_management','read_workspace'],['vestahome/board_management','save'],['vestahome/board_management','keep_current']]);
  assert.deepEqual(JSON.parse(calls[2].settings),{baseline:'b'.repeat(64),confirm:true});
  hass.callWS=async()=>{throw {code:'board_settings_changed',message:'private'};};await assert.rejects(client.save({}));assert.equal(client.uncertain,true);assert.equal(calls.length,3);
});

test('A lost recovery reply consumes its exact review and only permits an authoritative read',async()=>{
  for(const keep of [false,true]){
    const calls=[],before=snapshot({recovery:{can_finish:true,requested:{preferred_entry_id:null,boards:[]}}});
    const hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{
      calls.push(command.action);
      if(command.action==='read_workspace')return {boards:calls.length===1?before:snapshot(),note:noteMetadata()};
      throw Error('lost after recovery');
    }};
    const client=new BoardSettingsClient(()=>hass);
    await client.readWorkspace();
    await assert.rejects(client.recover('b'.repeat(64),keep));
    await assert.rejects(client.recover(before.baseline,keep));
    await assert.rejects(client.recover(before.baseline,keep));
    assert.equal(client.uncertain,true);
    await client.readWorkspace();
    assert.equal(client.uncertain,false);
    assert.deepEqual(calls,['read_workspace',keep?'keep_current':'finish','read_workspace']);
  }
});

test('Recovery snapshot keeps Save blocked until an authoritative review is completed',async()=>{
  let reply=snapshot({recovery:{can_finish:false,requested:{preferred_entry_id:null,boards:[]}}});
  const client=new BoardSettingsClient(()=>({connection,user:{id:'admin',is_admin:true},callWS:async command=>command.action==='read_workspace'?{boards:reply,note:null}:reply})),connection={};
  await client.readWorkspace();assert.equal(client.uncertain,true);await assert.rejects(client.save({}));reply=snapshot();await client.recover(reply.baseline,true);assert.equal(client.uncertain,false);
});

test('Settings retain the Assistant name on open, cancel and explicit Save without changing the native before-image',()=>dom(async()=>{
  const {panel,nodes}=fixture();panel.workspace.entryId='playground';panel.workspace.name=new Element();panel.adopt(boardManagementSnapshot(snapshot()));
  assert.equal(nodes.get('[data-board-rows]').children[1].children[0].children[0].textContent,'Playground Assistant');
  assert.equal(panel.workspace.name.textContent,'Playground Assistant');assert.equal(panel.workspace.capabilities.boards[1].name,'Playground Assistant');
  assert.equal(panel.fields.get('playground').name.value,'Playground Assistant');assert.equal(panel.fields.get('playground').name.readOnly,false);
  assert.equal(panel.snapshot.boards[1].name,'Playground Assistant');assert.equal(panel.dirty(),false);
  panel.editing='playground';panel.fields.get('playground').name.value='Draft';panel.cancelEditor();assert.equal(panel.fields.get('playground').name.value,'Playground Assistant');
  let saved;panel.client.save=async draft=>{saved=draft;return boardManagementSnapshot(snapshot());};await panel.save();
  assert.equal(saved.native_before[1].name,'Playground Assistant');assert.equal(saved.native_after[1].name,'Playground Assistant');
  assert.equal(panel.workspace.name.textContent,'Playground Assistant');
}));

test('Combined drafts capture name, Area, reads, appearance and startup together without changing active content',()=>dom(async()=>{
  const {panel,nodes}=fixture(),initial=snapshot();initial.boards[0].subscribe_to_updates=false;panel.adopt(boardManagementSnapshot(initial));const before=structuredClone(panel.workspace.draft),active=panel.workspace.entryId;
  const fields=panel.fields.get('physical');fields.name.value='Renamed';fields.area.value='living';fields.polling.checked=false;panel.inputs.get('physical').value='White';nodes.get('[data-preferred]').value='playground';
  let saved;panel.client.save=async draft=>{saved=draft;return boardManagementSnapshot(snapshot({revision:'1'}));};await panel.save();
  assert.equal(saved.baseline,'a'.repeat(64));assert.deepEqual(saved.native_after[0],{entry_id:'physical',name:'Renamed',virtual:false,device_id:'device-a',area_id:'living',polling:false,origin:'',subscribe_to_updates:false});
  assert.equal(saved.appearances[0].appearance,'White');assert.equal(saved.preferred_entry_id,'playground');assert.equal(saved.native_before[0].name,'Physical');assert.equal(panel.workspace.entryId,active);assert.deepEqual(panel.workspace.draft,before);
}));

test('Physical polling is a per-board draft beside Room, with 15-minute steps and clamped ends',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));panel.editing='physical';panel.draw();
  const interval=panel.fields.get('physical').pollInterval;
  const layout=interval.parent.parent.parent;
  assert.deepEqual(layout.children.map(child=>child.dataset.boardField),['location','poll-interval']);
  assert.equal(interval.value,'30');
  assert.equal(panel.fields.get('playground').pollInterval,undefined);
  const [up,down]=interval.parent.children[1].children;
  up.onclick();assert.equal(interval.value,'45');assert.equal(panel.dirty(),true);
  interval.value='12';down.onclick();assert.equal(interval.value,'5');
  interval.value='172';up.onclick();assert.equal(interval.value,'180');
  let saved;panel.client.save=async draft=>{saved=draft;return boardManagementSnapshot(snapshot({boards:[{...row(),poll_interval_minutes:180},row(true)]}));};
  await panel.save();
  assert.equal(saved.native_before[0].poll_interval_minutes,undefined);
  assert.equal(saved.native_after[0].poll_interval_minutes,180);
  assert.equal(panel.fields.get('physical').pollInterval.value,'180');
  panel.adopt(boardManagementSnapshot(snapshot({boards:[{...row(),poll_interval_minutes:180},row(true)]})));
  assert.equal(panel.q('[data-board-rows]').querySelectorAll('*').find(node=>node.className==='settings-board-read-status muted').textContent,'Automatic Reads:\n180 minutes');
}));

test('Board editor Cancel restores all native fields; unsaved metadata blocks separate setup actions',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));panel.editing='physical';const fields=panel.fields.get('physical');fields.name.value='Edited';fields.area.value='living';fields.polling.checked=false;panel.inputs.get('physical').value='White';
  assert.equal(panel.dirty(),true);assert.equal(panel.canNativeAction(),false);panel.cancelEditor();assert.equal(panel.dirty(),false);assert.equal(panel.canNativeAction(),true);assert.equal(fields.name.value,'Physical');assert.equal(fields.area.value,'');assert.equal(fields.polling.checked,true);
}));

test('Physical Edit keeps read-only identity in header metadata and feedback beside actions',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));panel.editing='physical';panel.draw();
  const editor=panel.editorDialog,metadata=editor.children.find(node=>Object.hasOwn(node.dataset,'dialogHeaderMeta'));
  assert.ok(metadata);assert.equal(metadata.tagName,'small');assert.equal(metadata.title,'');
  const footer=editor.children.find(node=>node.tagName==='footer');assert.equal(footer.children[0].role,'status');
  assert.ok(footer.children[0].className.includes('board-action-feedback'));assert.equal(footer.children[1].textContent,'cancel');assert.equal(footer.children[2].textContent,T.save);
  assert.equal(panel.fields.get('physical').origin.focused,true);
}));

test('Address check feedback distinguishes success and failure and clears on editing',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));panel.editing='physical';panel.draw();
  const editor=panel.editorDialog,footer=editor.children.find(node=>node.tagName==='footer'),feedback=footer.children[0],input=panel.fields.get('physical').origin,board=panel.snapshot.boards[0];
  input.value='board.local';const plug=editor.querySelectorAll('button').find(button=>Object.hasOwn(button.dataset,'setupDiscover'));
  const success={entry_id:board.entry_id,tested_origin:input.value};
  panel.workspace.hass.callWS=async request=>{assert.deepEqual(JSON.parse(request.settings),{entry_id:board.entry_id,origin:'board.local'});return success;};
  await plug.onclick();
  assert.match(feedback.className,/success/);assert.equal(feedback.role,'status');assert.ok(feedback.textContent);
  for(const code of ['invalid_origin','address_unreachable']){
    panel.workspace.hass.callWS=async()=>{throw {code};};await plug.onclick();
    assert.match(feedback.className,/error/);assert.equal(feedback.role,'alert');assert.equal(input['aria-invalid'],'true');
    assert.ok(editor.querySelectorAll('small').some(node=>node.textContent===T.setupErrors[code]));
    assert.equal(input.value,'board.local');assert.equal(input.focused,true);assert.equal(panel.client.uncertain,false);
  }
  for(const stale of [{...success,tested_origin:'other.local'},{...success,entry_id:'other'},{}]){
    panel.workspace.hass.callWS=async()=>stale;await plug.onclick();
    assert.equal(feedback.textContent,T.addressCheckFailed);
  }
  editor.children.find(node=>(node.className||'').includes('settings-board-editor-fields')).emit('input');assert.equal(feedback.textContent,'');assert.match(feedback.className,/muted/);
}));

test('Address checks never paint obsolete results into a changed input or replacement editor',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));panel.editing='physical';panel.draw();
  const feedback=panel.editorDialog.children.find(node=>node.tagName==='footer').children[0],input=panel.fields.get('physical').origin,board=panel.snapshot.boards[0];
  input.value='http://synthetic.invalid';let pending=deferred();panel.workspace.hass.callWS=()=>pending.promise;
  let task=panel.checkAddress(board,input.value,feedback);input.value='http://changed.invalid';pending.resolve({});await task;assert.equal(feedback.textContent,'');
  pending=deferred();task=panel.checkAddress(board,input.value,feedback);panel.editorDialog=new Element('dialog');pending.reject(Error('obsolete'));await task;
  assert.equal(feedback.textContent,'');assert.notEqual(input['aria-invalid'],'true');
}));

test('Playground has native Area editing but no physical Test/Delete controls or notification checkbox',()=>dom(()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const cards=nodes.get('[data-board-rows]').children;
  const titles=card=>card.children[2].children.filter(child=>child.tagName==='button').map(button=>button.title);
  assert.ok(titles(cards[0]).includes('hide'));assert.ok(titles(cards[1]).includes('hide'));
  assert.ok(titles(cards[0]).includes(T.test));assert.ok(titles(cards[0]).some(title=>title?.startsWith(T.remove+' ')));
  assert.ok(!titles(cards[1]).includes(T.test));assert.ok(!titles(cards[1]).some(title=>title?.startsWith(T.remove+' ')));
  assert.equal(panel.fields.get('playground').area.disabled,false);
  panel.editing='playground';panel.draw();const labels=nodes.get('[data-board-rows]').children[1].children[3].children.find(child=>(child.className||'').split(' ').includes('settings-board-editor-fields')).children.filter(child=>child.tagName==='label').map(child=>child.textContent);
  assert.ok(labels.includes(T.area));assert.ok(!labels.includes(T.polling));assert.ok(!labels.some(label=>/subscrib|notif/i.test(label)));
}));

test('Invalid local names never dispatch or create an uncertain Save',()=>dom(async()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));panel.fields.get('physical').name.value=' ';panel.client.save=()=>assert.fail('invalid local draft must not dispatch');await panel.save();assert.equal(panel.client.uncertain,false);assert.match(nodes.get('[data-board-error]').textContent,/name/);
}));

test('Connection Test is read-only and leaves drafts and observed stream ownership alone',()=>dom(async()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[],before=structuredClone(panel.workspace.draft);panel.workspace.hass.callWS=async command=>{calls.push(command);return {current:'ignored response'};};await panel.testConnection(panel.snapshot.boards[0]);assert.deepEqual(calls,[{type:'vestahome/refresh',entry_id:'physical'}]);assert.deepEqual(panel.workspace.draft,before);
  assert.equal(nodes.get('[data-board-status]').children[0].textContent,'Physical: Connection read succeeded.');
  assert.doesNotMatch(nodes.get('[data-board-status]').children[0].textContent,/nothing was published/i);
}));

test('Settings board loading keeps the footer silent while pending and still reports failure',()=>dom(async()=>{
  const {panel,nodes}=fixture(),read=deferred();panel.client.readWorkspace=()=>read.promise;
  const work=panel.open();
  assert.equal(panel.busy,true);assert.equal(nodes.get('[data-board-status]').textContent,'');
  assert.equal(nodes.get('[data-board-save]').disabled,true);
  read.reject(Error('synthetic failure'));await work;
  assert.ok(nodes.get('[data-board-error]').textContent);assert.equal(nodes.get('[data-board-status]').textContent,'');
}));

test('Reopening Settings retires a held workspace read without blocking or unlocking its successor',()=>dom(async()=>{
  const {panel}=fixture(),old=deferred(),fresh=deferred(),calls=[];
  const hass=panel.workspace.hass;hass.user={id:'admin',is_admin:true};
  hass.callWS=command=>{calls.push(command.action);return calls.length===1?old.promise:fresh.promise;};
  panel.client=new BoardSettingsClient(()=>hass);
  const retired=panel.open();
  panel.close();
  const replacement=panel.open();
  assert.deepEqual(calls,['read_workspace','read_workspace']);
  old.resolve({boards:snapshot(),note:null});
  await retired;
  assert.equal(panel.client.busy,true);
  assert.equal(panel.snapshot,null);
  fresh.resolve({boards:snapshot({revision:'1'}),note:noteMetadata()});
  await replacement;
  assert.equal(panel.snapshot.revision,'1');
  assert.equal(panel.snapshot.boards.length,3);
}));

test('Settings board saving keeps the footer silent and retains uncertain-outcome recovery',()=>dom(async()=>{
  const {panel,nodes}=fixture(),save=deferred();panel.adopt(boardManagementSnapshot(snapshot()));panel.client.save=()=>save.promise;
  const work=panel.save();
  assert.equal(panel.busy,true);assert.equal(nodes.get('[data-board-status]').textContent,'');
  save.reject(Error('synthetic lost reply'));await work;
  assert.equal(panel.client.uncertain,true);assert.ok(nodes.get('[data-board-error]').textContent);
  assert.equal(nodes.get('[data-board-status]').textContent,'');
}));

test('Hide and show for all four targets recover a lost reply with a single read and no resend',()=>dom(async()=>{
  for(const product of ['Flagship','Note'])for(const virtual of [false,true]){
    const {panel,nodes}=fixture(),calls=[];
    const virtualNote=virtual&&product==='Note',entry=virtualNote?VIRTUAL_NOTE_STARTUP_ENTRY_ID:row(virtual).entry_id;
    let visible=true,revision=0,preferred=entry;
    const current=()=>({
      boards:snapshot({revision:String(virtualNote?Number(!preferred):revision),preferred_entry_id:preferred,
        boards:virtualNote?[row(true)]:[{...row(virtual),...(product==='Note'?{product}:{}),visible}]}),
      note:virtualNote?noteMetadata({visible,revision}):null,
    });
    const hass=panel.workspace.hass;hass.user={id:'admin',is_admin:true};
    hass.callWS=async command=>{
      calls.push(command.action);
      if(command.action==='read_workspace')return current();
      assert.equal(command.action,'save_target');
      assert.deepEqual(JSON.parse(command.settings),{revision:current().boards.revision,baseline:'a'.repeat(64),entry_id:entry,
        ...(virtualNote?{target_revision:revision}:{}),visible:!visible});
      visible=!visible;revision++;preferred=null;
      throw Error('synthetic reply lost after commit');
    };
    panel.client=new BoardSettingsClient(()=>hass);
    panel.adopt(boardWorkspaceSnapshot(current()));
    const target=virtualNote?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:entry;
    const reviewed=()=>panel.snapshot.boards.find(board=>board.entry_id===target);
    for(const requested of [false,true]){
      const card=nodes.get('[data-board-rows]').children.find(row=>row.dataset.boardId===target);
      const button=card.querySelectorAll('button').find(candidate=>candidate.title===(requested?'show':'hide'));
      assert.ok(button);
      await button.onclick();
      assert.equal(panel.client.uncertain,true);
      assert.equal(reviewed().visible,!requested);
      assert.equal(panel.canNativeAction(),false);
      await button.onclick();
      await panel.open();
      assert.equal(panel.client.uncertain,false);
      assert.equal(reviewed().visible,requested);
      assert.equal(panel.snapshot.preferred_entry_id,null);
      assert.equal(nodes.get('[data-preferred]').value,'');
    }
    assert.deepEqual(calls,['save_target','read_workspace','save_target','read_workspace']);
  }
}));

test('Virtual room-only edits use native device availability and registry review without changing Current',()=>dom(async()=>{
  for(const target of ['playground',VIRTUAL_NOTE_WORKSPACE_TARGET_ID]){
    const {panel}=fixture(),hass=panel.workspace.hass,commands=[];
    const boards=snapshot(),note=noteMetadata();
    const binding=target==='playground'?boards.boards[1]:note;
    binding.device_id=null;
    panel.adopt(boardWorkspaceSnapshot({boards,note}));
    assert.equal(panel.fields.get(target).area.disabled,true);
    binding.device_id='synthetic-device';
    hass.user={id:'admin',is_admin:true};
    hass.callWS=async command=>{
      commands.push(command);
      if(target==='playground')binding.area_id='living';
      else note.profile.area_id='living';
      boards.baseline='b'.repeat(64);
      return {boards,note};
    };
    panel.client=new BoardSettingsClient(()=>hass);
    panel.adopt(boardWorkspaceSnapshot({boards,note}));
    panel.editing=target;
    assert.equal(panel.fields.get(target).area.disabled,false);
    panel.fields.get(target).area.value='living';
    await panel.save();
    assert.equal(panel.client.uncertain,false);
    assert.equal(panel.snapshot.baseline,boards.baseline);
    assert.equal(panel.snapshot.boards.at(-1).target_revision,0);
    assert.equal(panel.fields.get(target).area.value,'living');
    assert.equal(commands.length,1);
    assert.equal(commands[0].action,'save_target');
    assert.equal(JSON.parse(commands[0].settings).baseline,'a'.repeat(64));
  }
}));

test('Virtual room assignments and clearing use Settings only and reconcile lost replies with one read',()=>dom(async()=>{
  for(const target of ['playground',VIRTUAL_NOTE_WORKSPACE_TARGET_ID]){
    const {panel}=fixture(),hass=panel.workspace.hass,calls=[];
    const envelope={boards:snapshot(),note:noteMetadata()};
    const binding=target==='playground'?envelope.boards.boards[1]:envelope.note.profile;
    hass.user={id:'admin',is_admin:true};
    hass.callWS=async command=>{
      assert.equal(command.type,'vestahome/board_management');
      calls.push(command.action);
      if(command.action==='read_workspace')return envelope;
      assert.equal(command.action,'save_target');
      binding.area_id=JSON.parse(command.settings).profile.area_id;
      envelope.boards.baseline=(binding.area_id?'b':'c').repeat(64);
      throw Error('Reply lost after assignment');
    };
    panel.client=new BoardSettingsClient(()=>hass);
    await panel.open();
    for(const area of ['living','']){
      panel.editing=target;
      panel.fields.get(target).area.value=area;
      await panel.save();
      assert.equal(panel.client.uncertain,true);
      await panel.save();
      await panel.open();
      assert.equal(panel.client.uncertain,false);
      assert.equal(panel.fields.get(target).area.value,area);
      assert.equal(binding.area_id,area||null);
    }
    assert.deepEqual(calls,['read_workspace','save_target','read_workspace','save_target','read_workspace']);
  }
}));

test('Both virtual editors save color and room independently of the startup draft and share its save and clear',()=>dom(async()=>{
  for(const isNote of [false,true]){
    const {panel,nodes}=fixture(),calls=[],hass=panel.workspace.hass;
    const entry=isNote?VIRTUAL_NOTE_STARTUP_ENTRY_ID:'playground',id=isNote?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:entry;
    const envelope={boards:snapshot(),note:noteMetadata()};
    hass.user={id:'admin',is_admin:true};
    hass.callWS=async command=>{
      calls.push(command.action);
      if(command.action==='read_workspace')return envelope;
      const draft=JSON.parse(command.settings),{boards,note}=envelope;
      if(command.action==='set_startup'){
        assert.deepEqual(draft,{revision:boards.revision,baseline:boards.baseline,preferred_entry_id:boards.preferred_entry_id?null:entry});
        boards.preferred_entry_id=draft.preferred_entry_id;
        boards.revision=String(Number(boards.revision)+1);
        return envelope;
      }
      const profile={appearance:'White',area_id:'living',...(isNote?{}:{special_bit:'Heart'})};
      assert.deepEqual(draft,{revision:'0',baseline:boards.baseline,entry_id:entry,...(isNote?{target_revision:0}:{}),profile});
      if(isNote){note.profile=profile;note.revision++;}
      else{Object.assign(boards.boards[1],profile);boards.revision='1';}
      return envelope;
    };
    panel.client=new BoardSettingsClient(()=>hass);
    await panel.open();
    const card=()=>nodes.get('[data-board-rows]').children.find(row=>row.dataset.boardId===id);
    card().children[2].children[2].onclick();
    card().children[2].children[0].onclick();
    assert.equal(panel.editing,id);
    assert.equal(panel.fields.get(id).area.disabled,false);
    panel.fields.get(id).area.value='living';
    panel.inputs.get(id).value='White';
    await panel.save();
    assert.equal(panel.editing,null);
    assert.equal(panel.fields.get(id).area.value,'living');
    assert.equal(panel.inputs.get(id).value,'White');
    assert.equal(panel.snapshot.preferred_entry_id,null);
    assert.equal(nodes.get('[data-preferred]').value,entry);
    await panel.save();
    assert.equal(panel.snapshot.preferred_entry_id,entry);
    card().children[2].children[2].onclick();
    await panel.save();
    assert.equal(panel.snapshot.preferred_entry_id,null);
    assert.equal(panel.dirty(),false);
    assert.deepEqual(calls,['read_workspace','save_target','set_startup','set_startup']);
  }
}));

test('Connection Test names the HA display board in success and failure results',()=>dom(async()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));
  panel.workspace.hass.devices={physical:{identifiers:[['vestahome','physical']],name_by_user:'Kitchen board'}};
  panel.workspace.hass.callWS=async()=>({});await panel.testConnection(panel.snapshot.boards[0]);
  assert.equal(nodes.get('[data-board-status]').children[0].textContent,'Kitchen board: Connection read succeeded.');
  panel.workspace.hass.callWS=async()=>{throw Error('synthetic failure');};await panel.testConnection(panel.snapshot.boards[0]);
  assert.equal(nodes.get('[data-board-error]').textContent,'Kitchen board: Connection test failed. Last observed content is retained.');
}));

test('Connection Test cannot publish feedback after its connection is replaced',()=>dom(async()=>{
  const {panel,nodes}=fixture(),read=deferred();panel.adopt(boardManagementSnapshot(snapshot()));panel.workspace.hass.callWS=()=>read.promise;
  const work=panel.testConnection(panel.snapshot.boards[0]);panel.workspace.hass={connection:{}};read.resolve({});await work;
  assert.equal(nodes.get('[data-board-status]').children.length,0);assert.equal(nodes.get('[data-board-error]').textContent,'');
}));

test('Retained card actions resolve the newly reviewed target and retired controls cannot write',()=>dom(async()=>{
  const {panel,nodes}=fixture(),tested=[],removed=[];
  panel.adopt(boardManagementSnapshot(snapshot()));
  const card=nodes.get('[data-board-rows]').children[0],actions=card.children[2].children;
  const remove=actions.find(action=>action.title?.startsWith(T.remove)),check=actions.find(action=>action.textContent===T.test);
  panel.adopt(boardManagementSnapshot(snapshot({revision:'1'})));
  assert.equal(nodes.get('[data-board-rows]').children[0],card);
  panel.testConnection=board=>tested.push(board);
  panel.native.remove=board=>removed.push(board);
  await check.onclick();await remove.onclick();
  assert.equal(tested[0],panel.snapshot.boards[0]);
  assert.equal(removed[0],panel.snapshot.boards[0]);
  panel.adopt(boardManagementSnapshot(snapshot({boards:[row(true)]})));
  await check.onclick();await remove.onclick();
  assert.equal(tested.length,1);
  assert.equal(removed.length,1);
}));

test('A peer holding the shared Settings lease after commit cannot invalidate a verified favorite',()=>dom(async()=>{
  for(const target of ['playground',VIRTUAL_NOTE_STARTUP_ENTRY_ID]){
    const {panel,nodes}=fixture(),hass=panel.workspace.hass,calls=[];
    const note=noteMetadata(),boards=snapshot({preferred_entry_id:target,revision:'1'});
    hass.user={id:'admin',is_admin:true};
    hass.callWS=async command=>{
      calls.push(command.action);
      if(command.action==='set_startup')return {boards,note};
      // Another tab is reading the committed state when our reply arrives.
      throw {code:'settings_busy'};
    };
    panel.client=new BoardSettingsClient(()=>hass);
    panel.adopt(boardWorkspaceSnapshot({boards:snapshot(),note}));
    nodes.get('[data-preferred]').value=target;
    await panel.save();
    assert.deepEqual(calls,['set_startup']);
    assert.equal(panel.client.uncertain,false);
    assert.equal(panel.snapshot.preferred_entry_id,target);
    assert.equal(panel.snapshot.boards.at(-1).target_revision,note.revision);
    assert.equal(nodes.get('[data-board-error]').textContent,'');
  }
}));

test('A favorite notification cannot take the workspace read lease from the saving panel',()=>dom(async()=>{
  for(const target of ['playground',VIRTUAL_NOTE_STARTUP_ENTRY_ID]){
    const {panel,nodes}=fixture(),workspace=panel.workspace,hass=workspace.hass;
    const note=noteMetadata(),initial=snapshot(),result=snapshot({preferred_entry_id:target,revision:'1'});
    workspace.settingsPanel={dialog:panel.settings.dialog,boards:panel};
    const observer=workspace.nativeRoomRefresh=new NativeRoomRefresh(workspace);
    let reads=0,writes=0,leased=false,collisions=0;
    const held=deferred();
    hass.user={id:'admin',is_admin:true};
    hass.callWS=async command=>{
      if(command.action==='set_startup'){
        writes++;
        // The post-commit notification can reach the browser before the reply.
        void observer.refresh();
        void observer.refresh();
        return {boards:result,note};
      }
      assert.equal(command.action,'read_workspace');
      if(leased){collisions++;throw {code:'settings_busy'};}
      leased=true;reads++;
      await held.promise;
      leased=false;
      return {boards:result,note};
    };
    panel.client=new BoardSettingsClient(()=>hass);
    panel.adopt(boardWorkspaceSnapshot({boards:initial,note}));
    nodes.get('[data-preferred]').value=target;
    const saving=panel.save();
    await new Promise(resolve=>setImmediate(resolve));
    held.resolve();
    await saving;
    await observer.task;
    assert.equal(collisions,0);
    assert.equal(writes,1);
    assert.equal(reads,1);
    assert.equal(panel.client.uncertain,false);
    assert.equal(panel.snapshot.preferred_entry_id,target);
    assert.equal(nodes.get('[data-board-error]').textContent,'');
    assert.equal(nodes.get('[data-board-status]').textContent,'');
  }
}));

test('A peer change during favorite readback refreshes once after the local receipt',()=>dom(async()=>{
  const {panel,nodes}=fixture(),workspace=panel.workspace,hass=workspace.hass;
  workspace.settingsPanel={dialog:panel.settings.dialog,boards:panel};
  const observer=workspace.nativeRoomRefresh=new NativeRoomRefresh(workspace);
  const note=noteMetadata(),initial=snapshot(),local=snapshot({revision:'1',preferred_entry_id:'playground'});
  const peer=snapshot({revision:'2',preferred_entry_id:VIRTUAL_NOTE_STARTUP_ENTRY_ID});
  const calls=[];
  hass.user={id:'admin',is_admin:true};
  hass.callWS=async command=>{
    calls.push(command.action);
    if(command.action==='set_startup'){
      void observer.refresh();
      void observer.refresh();
      return {boards:local,note};
    }
    return {boards:peer,note};
  };
  panel.client=new BoardSettingsClient(()=>hass);
  panel.adopt(boardWorkspaceSnapshot({boards:initial,note}));
  nodes.get('[data-preferred]').value='playground';
  await panel.save();
  await observer.task;
  assert.deepEqual(calls,['set_startup','read_workspace']);
  assert.equal(panel.snapshot.preferred_entry_id,VIRTUAL_NOTE_STARTUP_ENTRY_ID);
  assert.equal(nodes.get('[data-preferred]').value,VIRTUAL_NOTE_STARTUP_ENTRY_ID);
  assert.equal(panel.client.uncertain,false);
}));

test('A favorite review retired behind a pending metadata read stays unsent',()=>dom(async()=>{
  const {panel,nodes}=fixture(),workspace=panel.workspace,hass=workspace.hass;
  workspace.settingsPanel={dialog:panel.settings.dialog,boards:panel};
  const observer=workspace.nativeRoomRefresh=new NativeRoomRefresh(workspace);
  const held=deferred(),calls=[],initial={boards:snapshot(),note:noteMetadata()};
  hass.user={id:'admin',is_admin:true};
  hass.callWS=async command=>{calls.push(command.action);return held.promise;};
  panel.client=new BoardSettingsClient(()=>hass);
  panel.adopt(boardWorkspaceSnapshot(initial));
  nodes.get('[data-preferred]').value='playground';
  const pending=observer.refresh();
  const saving=panel.save();
  panel.settings.pageName='home';
  held.resolve(initial);
  await Promise.all([pending,saving]);
  assert.deepEqual(calls,['read_workspace']);
  assert.equal(panel.client.uncertain,false);
  assert.equal(panel.busy,false);
}));

test('Leaving Settings during a favorite write requires a read on return, including for a cleared favorite',()=>dom(async()=>{
  const {panel,nodes}=fixture(),held=deferred(),calls=[];
  const initial=snapshot({preferred_entry_id:'playground'});
  const hass=panel.workspace.hass;hass.user={id:'owner',is_admin:true};
  hass.callWS=async command=>{
    calls.push(command.action);
    if(command.action==='set_startup')return held.promise;
    return {boards:snapshot({revision:'1'}),note:null};
  };
  panel.client=new BoardSettingsClient(()=>hass);
  panel.adopt(boardManagementSnapshot(initial));
  nodes.get('[data-preferred]').value='';
  const sending=panel.save();
  panel.settings.pageName='home';
  held.resolve({boards:snapshot({revision:'1'}),note:null});await sending;
  assert.equal(panel.client.uncertain,true);
  panel.settings.pageName='boards';
  await panel.save();await panel.open();
  assert.deepEqual(calls,['set_startup','read_workspace']);
  assert.equal(panel.snapshot.preferred_entry_id,null);
  assert.equal(panel.client.uncertain,false);
}));

test('Delete is explicit, physical-only, one-shot, and fenced against a replaced confirmation snapshot',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>calls.push(args);panel.confirm=async()=>false;await panel.native.remove(panel.snapshot.boards[0]);assert.equal(calls.length,0);
  panel.confirm=async()=>true;panel.open=async()=>{};await panel.native.remove(panel.snapshot.boards[1]);assert.equal(calls.length,0);await panel.native.remove(panel.snapshot.boards[0]);assert.deepEqual(calls,[['DELETE','config/config_entries/entry/physical']]);
  const wait=deferred();panel.confirm=()=>wait.promise;const pending=panel.native.remove(panel.snapshot.boards[0]);panel.snapshot=boardManagementSnapshot(snapshot({baseline:'b'.repeat(64)}));wait.resolve(true);await pending;assert.equal(calls.length,1);
}));

test('Unknown Delete outcome prevents automatic repeat until explicit refresh',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));let count=0;panel.confirm=async()=>true;panel.workspace.hass.callApi=async()=>{count++;throw new Error('private');};await panel.native.remove(panel.snapshot.boards[0]);await panel.native.remove(panel.snapshot.boards[0]);assert.equal(count,1);assert.equal(panel.client.uncertain,true);
}));

test('Confirmed deletion refreshes metadata and selects the next physical board or Assistant fallback',()=>dom(async()=>{
  for(const physicalRemains of [true,false]){
    const {panel}=fixture(),other={...row(),entry_id:'second',name:'Second'};
    panel.adopt(boardManagementSnapshot(snapshot({boards:[row(),other,row(true)]})));
    panel.workspace.entryId='physical';const calls=[];panel.confirm=async()=>true;panel.workspace.hass.callApi=async(...args)=>calls.push(args);
    panel.workspace.picker={value:'physical'};
    panel.workspace.selectEditorTarget=async target=>{panel.workspace.entryId=target;};
    panel.open=async()=>panel.adopt(boardManagementSnapshot(snapshot({boards:physicalRemains?[other,row(true)]:[row(true)]})));
    await panel.native.remove(panel.snapshot.boards[0]);assert.deepEqual(calls,[['DELETE','config/config_entries/entry/physical']]);
    assert.equal(panel.workspace.entryId,physicalRemains?'second':'playground');assert.equal(panel.client.uncertain,false);
  }
}));

test('A confirmed physical Note update reaches the picker before the fallback is selected',()=>dom(()=>{
  const {panel}=fixture(),workspace=panel.workspace,seen=[];
  const physical={...row(),visible:false},note={...row(),entry_id:'note-id',product:'Note',name:'Renamed Note'};
  workspace.entryId=physical.entry_id;workspace.picker={value:physical.entry_id};
  workspace.updatePicker=()=>seen.push(workspace.capabilities.boards.map(board=>board.name));
  workspace.selectEditorTarget=async target=>seen.push(target);
  panel.adopt(boardManagementSnapshot(snapshot({boards:[physical,note]})));
  assert.deepEqual(seen,[['Renamed Note'],'note-id']);
}));

test('Imported location resolves a matching room and blocks mismatches until explicit room selection',()=>dom(()=>{
  for(const location of ['Living room','Unknown room']){
    const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;
    actions.show({type:'form',flow_id:'flow-import',step_id:'board',data_schema:[{name:'board_id',default:'SYNTHETIC'},{name:'origin',default:'http://synthetic.invalid'},{name:'api_key',default:'synthetic-key'},{name:'enablement_token',default:'synthetic-token'}],description_placeholders:{address_checked_origin:'http://synthetic.invalid',import_ready:'true',import_location:location}},null);
    const area=actions.dialog.querySelectorAll('select')[0],verify=actions.dialog.querySelectorAll('button').find(node=>node.className==='primary');
    assert.equal(area.value,location==='Living room'?'living':'');assert.equal(verify.disabled,location!=='Living room');
    if(location!=='Living room'){assert.equal(area['aria-invalid'],'true');area.value='living';area.emit('change');assert.equal(area['aria-invalid'],'false');assert.equal(verify.disabled,false);}
  }
}));

test('Missing and ambiguous imported rooms use the existing dropdown without a second dialog or confirmation',()=>dom(async()=>{
  for(const incoming of ['Unknown room','Living room','No Area']){
    const {panel}=fixture();const rooms=incoming==='Living room'?[{area_id:'living',name:'Living room'},{area_id:'other',name:'Living room'}]:[{area_id:'living',name:'Living room'}];
    panel.adopt(boardManagementSnapshot(snapshot({areas:rooms})));const actions=panel.native;actions.hass=panel.workspace.hass;
    actions.show({type:'form',flow_id:'room-import',step_id:'board',data_schema:[{name:'board_id',default:'SYNTHETIC'},{name:'origin',default:'http://synthetic.invalid'},{name:'api_key',default:'synthetic-key'},{name:'enablement_token',default:'synthetic-token'}],description_placeholders:{address_checked_origin:'http://synthetic.invalid',import_ready:'true',import_location:incoming}},null);
    const area=actions.dialog.querySelectorAll('select')[0],verify=actions.dialog.querySelectorAll('button').find(button=>button.className==='primary');
    const warning=area.parent.querySelectorAll('small').find(node=>node.id===area['aria-describedby']);
    assert.equal(area.parent.querySelectorAll('p').length,0);
    assert.equal(warning.textContent,`The imported location (${incoming}) does not match a Home Assistant room. Select a room or No room to continue.`);
    assert.equal(warning.hidden,false);assert.equal(area.value,'');assert.equal(verify.disabled,true);assert.equal(panel.workspace.shadowRoot.querySelectorAll('dialog').length,1);
    area.value=incoming==='Unknown room'?'':'living';area.emit('change');assert.equal(verify.disabled,false);assert.equal(warning.hidden,true);if(!area.value)assert.equal(actions.configurationMetadata().Location,'No Area');actions.close();
  }
}));

test('Explicit No room works without rooms; obsolete inline changes cannot admit a flow and cancellation clears transient credentials',()=>dom(async()=>{
  for(const mode of ['empty','obsolete']){
    const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot({areas:mode==='empty'?[]:[{area_id:'living',name:'Living room'}]})));const actions=panel.native,calls=[];actions.hass=panel.workspace.hass;actions.hass.callApi=async(...args)=>calls.push(args);
    actions.show({type:'form',flow_id:'held-room',step_id:'board',data_schema:[{name:'board_id',default:'SYNTHETIC'},{name:'origin',default:'http://synthetic.invalid'},{name:'api_key',default:'synthetic-key'},{name:'enablement_token',default:'synthetic-token'}],description_placeholders:{address_checked_origin:'http://synthetic.invalid',import_ready:'true',import_location:'Missing room'}},null);
    const dialog=actions.dialog,area=dialog.querySelectorAll('select')[0],credentials=[...actions.secretFields],verify=dialog.querySelectorAll('button').find(button=>button.className==='primary');
    if(mode==='empty'){assert.equal(verify.disabled,true);assert.equal(area.parent.querySelectorAll('p').length,0);area.value='';area.emit('change');assert.equal(verify.disabled,false);}else{panel.snapshot={...panel.snapshot};area.value='living';area.emit('change');assert.equal(verify.disabled,true);assert.deepEqual(calls,[]);}
    actions.close();assert.equal(dialog.removed,true);assert.ok(credentials.every(field=>field.value===''));assert.deepEqual(calls,[['DELETE','config/config_entries/flow/held-room']]);
  }
}));

test('Physical import sends the explicit No room choice and retains it after a verification error',()=>dom(async()=>{
  for(const product of ['Flagship','Note']){
    const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot({areas:[]})));
    const actions=panel.native,calls=[];actions.hass=panel.workspace.hass;
    const form={type:'form',flow_id:'room-import',step_id:'board',
      description_placeholders:{address_checked_origin:'http://synthetic.invalid',import_ready:'true',import_location:'Missing room',configuration_product:product},
      data_schema:[{name:'board_id',default:'SYNTHETIC'},{name:'origin',default:'http://synthetic.invalid'}]};
    actions.hass.callApi=async(...args)=>{
      calls.push(args);return {...form,errors:{base:'cannot_connect'},data_schema:[...form.data_schema,{name:'area_reviewed',default:true}]};
    };
    actions.show({...form,data_schema:[...form.data_schema,{name:'api_key',default:'synthetic-key'},{name:'enablement_token',default:'synthetic-token'}]},null);
    const verify=()=>actions.dialog.querySelectorAll('button').find(button=>button.className==='primary');
    const area=actions.dialog.querySelectorAll('select')[0];
    assert.equal(area.parent.querySelectorAll('small')[0].textContent,'The imported location (Missing room) does not match a Home Assistant room. Select a room or No room to continue.');
    assert.equal(verify().disabled,true);
    area.value='';area.emit('change');
    assert.equal(verify().disabled,false);
    await verify().onclick();
    assert.equal(calls[0][2].area_id,'');
    assert.equal(calls[0][2].area_reviewed,true);
    assert.equal(actions.dialog.querySelectorAll('select')[0]['aria-invalid'],'false');
    assert.equal(actions.configurationMetadata().Location,'No Area');
    assert.ok(actions.secretFields.every(field=>field.value===''));
    actions.close();
  }
}));

test('A lost native configuration import reply is recovered through Settings without submitting again',()=>dom(async()=>{
  for(const product of ['Flagship','Note']){
    const {panel}=fixture(),calls=[];const hass=panel.workspace.hass;
    hass.user={id:'admin',is_admin:true};
    const initial=snapshot();let saved=initial;
    panel.client=new BoardSettingsClient(()=>hass);
    panel.adopt(boardManagementSnapshot(initial));
    hass.callApi=async(method,path,input)=>{
      calls.push([method,path]);
      if(method==='DELETE')return;
      assert.equal(method,'POST');assert.equal(input.board_id,'SYNTHETIC-IMPORT');
      const board={...row(),entry_id:'imported',name:'Imported',board_id:input.board_id,...(product==='Note'?{product}:{})};
      saved={...initial,revision:'1',boards:[...initial.boards,board]};
      throw Error('synthetic reply lost after registration');
    };
    hass.callWS=async command=>{calls.push([command.type,command.action]);return {boards:saved,note:null};};
    const actions=panel.native;actions.hass=hass;
    actions.show({type:'form',flow_id:'import-original',step_id:'board',description_placeholders:{
      address_checked_origin:'http://imported.invalid',import_ready:'true',import_location:'Living room',configuration_product:product},
      data_schema:Object.entries({board_id:'SYNTHETIC-IMPORT',origin:'http://imported.invalid',name:'Imported',
        api_key:'synthetic-key',enablement_token:'synthetic-token',area_id:'living',area_reviewed:true}).map(([name,value])=>({name,default:value}))},null);
    await actions.dialog.querySelectorAll('button').find(button=>button.className==='primary').onclick();
    assert.equal(actions.dialog,null);
    assert.equal(panel.client.uncertain,true);
    await panel.open();
    const imported=panel.snapshot.boards.find(board=>board.entry_id==='imported');
    assert.equal(imported?.board_id,'SYNTHETIC-IMPORT');assert.equal(imported?.product??'Flagship',product);
    assert.equal(panel.client.uncertain,false);
    assert.equal(calls.filter(([method])=>method==='POST').length,1);
    assert.deepEqual(calls.at(-1),['vestahome/board_management','read_workspace']);
  }
}));

test('Native setup starts only the selected integration; late initial flow is cancelled after close',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const wait=deferred(),calls=[];panel.workspace.hass.callApi=(...args)=>{calls.push(args);return args[0]==='POST'?wait.promise:Promise.resolve();};
  const pending=panel.native.begin();panel.native.close();wait.resolve({type:'menu',flow_id:'late-flow'});await pending;assert.deepEqual(calls,[['POST','config/config_entries/flow',{handler:'vestahome'}],['DELETE','config/config_entries/flow/late-flow']]);assert.equal(panel.native.dialog,null);
}));

test('Product choice offers Note setup alongside Flagship and Playground',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;
  const calls=[];
  panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return {
    type:'form',step_id:'board',flow_id:'type-flow',data_schema:[{name:'name',default:'Vestaboard Note'}],
    description_placeholders:{configuration_product:'Note'},
  };};
  actions.show({type:'menu',step_id:'user',flow_id:'type-flow',menu_options:['board','note','playground']},null);
  const buttons=actions.dialog.querySelectorAll('button'),cards=buttons.filter(button=>button.dataset.setupType);
  assert.deepEqual(cards.map(card=>card.dataset.setupType),['board','note','array']);
  assert.ok(!cards[1].disabled);assert.equal(cards[1].title,cards[0].title);assert.equal(cards[2].disabled,true);
  assert.ok(buttons.some(button=>button.textContent===T.usePlayground));
  await cards[1].onclick();
  assert.deepEqual(calls[0][2],{next_step_id:'note'});
  assert.equal(actions.configurationMetadata().Product,'Note');
  assert.equal(actions.configurationMetadata().Bit,'Heart');
}));

test('Reconfigure leaves stored key blank; only explicit input is submitted and immediately cleared',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return {type:'abort',reason:'reconfigure_successful'};};panel.open=async()=>{};
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.show({type:'form',flow_id:'flow-a',step_id:'reconfigure',data_schema:[{name:'origin',default:'http://synthetic.invalid'}]},panel.snapshot.boards[0]);
  const dialog=actions.dialog,key=actions.key,form=dialog.querySelectorAll('form')[0];assert.equal(key.value,'');assert.equal(key.required,false);assert.equal(key.type,'password');assert.equal(key.autocomplete,'new-password');
  key.value='explicit-synthetic-key';form.onsubmit({preventDefault(){}});assert.equal(key.value,'');await Promise.resolve();assert.deepEqual(calls[0],['POST','config/config_entries/flow/flow-a',{origin:'http://synthetic.invalid',api_key:'explicit-synthetic-key'}]);assert.equal(actions.key,null);
}));

test('Physical setup stages full details before explicit authentication and clears secrets on back',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>{calls.push(args);const input=args[2];return input.action==='check_address'?{type:'form',flow_id:'flow-a',step_id:'board',data_schema:Object.entries(input).map(([name,value])=>({name,default:value})),description_placeholders:{address_checked_origin:input.origin,tested_origin:input.origin}}:{type:'create_entry'};};panel.open=async()=>{};
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.show({type:'form',flow_id:'flow-a',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://synthetic.invalid'}]},null);
  const dialog=actions.dialog,buttons=dialog.querySelectorAll('button'),form=dialog.querySelectorAll('form')[0],local=buttons.find(button=>button.textContent===T.localApi),back=buttons.find(button=>button.textContent===T.back);
  assert.equal(T.back,'back');assert.equal(T.next,'next');assert.equal(form.hidden,true);assert.equal(buttons.find(button=>button.dataset.setupUnavailable==='true').disabled,true);local.onclick();assert.equal(form.hidden,false);assert.ok(!form.querySelectorAll('input').some(field=>field.type==='password'));assert.deepEqual(calls,[]);
  const next=buttons.find(button=>button.textContent===T.next),name=form.querySelectorAll('input').find(field=>field.maxLength===100);name.value='Studio';
  await next.onclick();assert.equal(actions.setupStage,'authentication');assert.equal(calls[0][2].action,'check_address');assert.equal(calls[0][2].name,'Studio');
  actions.key.value='throw-away-synthetic';actions.dialog.querySelectorAll('button').find(button=>button.textContent===T.back).onclick();assert.equal(actions.key.value,'');assert.equal(actions.setupStage,'details');
  await actions.dialog.querySelectorAll('button').find(button=>button.textContent===T.next).onclick();assert.equal(calls.length,2);
  const current=actions.dialog.querySelectorAll('form')[0],existing=current.querySelectorAll('input').find(field=>field.type==='checkbox');
  existing.checked=true;existing.onchange();actions.secretFields[0].value='synthetic-token';actions.key.value='explicit-synthetic';await actions.dialog.querySelectorAll('button').find(button=>button.className==='primary').onclick();assert.deepEqual(calls[2],['POST','config/config_entries/flow/flow-a',{origin:'http://synthetic.invalid',name:'Studio',appearance:'Black',special_bit:'Heart',area_id:'',polling:true,board_id:'SYNTHETIC-BOARD-ID',enablement_token:'synthetic-token',api_key:'explicit-synthetic'}]);assert.equal(actions.key,null);
}));

test('Authentication labels and setup errors use the generated AppText pin',()=>{
  const labels={
    authentication:'SetupAuthenticationHeading',existingKey:'SetupExistingKeyChoice',
    token:'SetupEmailedToken',requestToken:'SetupRequestToken',enable:'SetupActivate',
    verify:'SetupValidateAndSave',key:'ApiKeyLabel',
    copyKey:'SetupCopyKey',downloadKey:'SetupSaveKey',keyBackupUnavailable:'SetupKeyBackupAvailabilityHelp',
    activateHelp:'SetupActivateHelp',keyCopied:'SetupKeyCopied',keyCopyFailed:'SetupKeyCopyUnavailable',
    keySaveFailed:'SetupKeyExportFailed',next:'SetupNext',back:'SetupBack',
    credentialHelp:'SetupCredentialHelp',keyBackupWarning:'SetupKeyBackupWarning',
    verificationFailed:'SetupVerificationFailed',checkAddress:'SetupDiscoverHelp',networkAddressHelp:'SetupAddressHelp',
  };
  for(const [key,symbol]of Object.entries(labels)){assert.equal(typeof P[symbol],'string');assert.equal(T[key],P[symbol],key);}
  assert.equal(T.setupErrors.board_type_mismatch,P.SetupBoardTypeMismatch);
  assert.notEqual(T.setupErrors.board_type_mismatch,T.verificationFailed);
  assert.equal(T.setupErrors.cannot_connect,T.verificationFailed);assert.equal(T.setupErrors.invalid_auth,T.verificationFailed);
  assert.equal(T.setupErrors.invalid_response,T.verificationFailed);
});

for(const product of ['Note','Flagship'])test(product+' setup sends only supported fields for the plug, Next and authentication',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));
  const actions=panel.native,calls=[],origin='board.local',resolved='http://board.local:7000';
  const details={board_id:'TEST-42',origin,name:'Studio',appearance:'Black',area_id:'',polling:true,...(product==='Note'?{}:{special_bit:'Degree'})};
  const response=(data,checked=false)=>({type:'form',flow_id:'flow-physical',step_id:'board',
    description_placeholders:{configuration_product:product,tested_origin:origin,...(checked?{address_checked_origin:resolved}:{})},
    data_schema:Object.entries(data).map(([name,value])=>({name,default:value}))});
  actions.hass=panel.workspace.hass;actions.setupStage='details';
  panel.workspace.hass.callApi=async(_method,_url,input)=>{
    calls.push(input);
    return input.action?response({...details,origin:resolved},input.action==='check_address'):{type:'create_entry'};
  };
  panel.open=async()=>{};actions.show(response(details),null);
  const buttons=()=>actions.dialog.querySelectorAll('button'),inputs=()=>actions.dialog.querySelectorAll('input');
  assert.ok(!inputs().some(field=>field.type==='password'));
  await buttons().find(button=>Object.hasOwn(button.dataset,'setupDiscover')).onclick();
  assert.deepEqual(calls[0],{board_id:'',origin,action:'test_address'});assert.equal(actions.setupStage,'details');
  const address=inputs().find(field=>field.maxLength===2048);
  assert.equal(address.value,origin);
  const feedback=actions.dialog.querySelectorAll('p').find(node=>node.className.includes('board-action-feedback'));
  assert.match(feedback.className,/success/);
  assert.equal(feedback.textContent,T.addressResponding);
  address.emit('input');assert.equal(feedback.textContent,'');
  await buttons().find(button=>button.textContent===T.next).onclick();
  assert.deepEqual(calls[1],{...details,action:'check_address'});
  assert.equal(actions.setupStage,'authentication');assert.ok(!inputs().some(field=>field.maxLength===100));
  assert.equal(inputs().filter(field=>field.type==='password').length,2);
  actions.key.value='synthetic-token';actions.key.oninput();
  await buttons().find(button=>button.className==='primary').onclick();
  assert.deepEqual(calls[2],{...details,origin:resolved,enablement_token:'synthetic-token'});
  assert.equal(calls.length,3);assert.equal(actions.dialog,null);
}));

for(const product of ['Note','Flagship'])for(const action of ['test_address','check_address']){
  test(product+' '+action+' retains the edited draft after invalid_origin and submits only the correction',()=>dom(async()=>{
    const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));
    const actions=panel.native,calls=[],origin='http://192.0.2.45/invalid-path';
    const details={board_id:'TEST-42',name:'Studio',origin,appearance:'White',polling:false,area_id:'studio',
      ...(product==='Flagship'?{special_bit:'Degree'}:{})};
    const response=(data,extra={})=>({type:'form',step_id:'board',flow_id:'address-review',
      description_placeholders:{configuration_product:product},data_schema:Object.entries(data).map(([name,value])=>({name,default:value})),...extra});
    actions.hass=panel.workspace.hass;actions.setupStage='details';
    actions.hass.callApi=async(_method,_url,input)=>{
      calls.push(input);
      if(calls.length===1)return response({origin:'',board_id:'',name:'Vestaboard '+product},{errors:{origin:'invalid_origin'}});
      const normalized='http://192.0.2.45:7000';
      return response({...details,origin:normalized},{description_placeholders:{configuration_product:product,tested_origin:'192.0.2.45',address_checked_origin:normalized}});
    };
    actions.show(response({...details,name:'Unedited',board_id:'',origin:''}),null);
    const fields=()=>actions.dialog.querySelectorAll('input'),find=max=>fields().find(input=>input.maxLength===max);
    const buttons=()=>actions.dialog.querySelectorAll('button');
    find(100).value=details.name;find(128).value=details.board_id;find(2048).value=origin;
    await buttons().find(b=>action==='test_address'?Object.hasOwn(b.dataset,'setupDiscover'):b.textContent===T.next).onclick();
    assert.deepEqual(calls,[action==='test_address'?{board_id:'',origin,action}:{...details,action}]);
    assert.equal(find(2048).value,origin);assert.equal(find(2048).disabled,false);
    assert.equal(find(2048)['aria-invalid'],'true');assert.equal(find(128).value,details.board_id);
    assert.equal(find(100).value,details.name);assert.equal(actions.setupStage,'details');
    assert.ok(!fields().some(field=>field.type==='password'));assert.equal(panel.client.uncertain,false);
    find(2048).value='192.0.2.45';
    await buttons().find(b=>b.textContent===T.next).onclick();
    assert.deepEqual(calls[1],{...details,origin:'192.0.2.45',action:'check_address'});
    assert.equal(calls.length,2);assert.equal(actions.setupStage,'authentication');
  }));
}

test('Add plug works before Board ID, ignores a replaced address and refuses an unrelated result',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='details';
  const start={type:'form',step_id:'board',flow_id:'incomplete',data_schema:[{name:'origin',default:'board.local'}]};
  actions.show(start,null);
  const dialog=actions.dialog,address=dialog.querySelectorAll('input').find(node=>node.maxLength===2048);
  const plug=dialog.querySelectorAll('button').find(button=>Object.hasOwn(button.dataset,'setupDiscover'));
  const pending=deferred(),sent=[];
  actions.hass.callApi=async(_method,_url,request)=>{sent.push(request);return pending.promise;};
  const check=plug.onclick();assert.equal(address.disabled,true);
  assert.deepEqual(sent,[{board_id:'',origin:'board.local',action:'test_address'}]);
  address.value='replacement.local';
  pending.resolve({...start,description_placeholders:{tested_origin:'board.local'}});await check;
  const feedback=dialog.querySelectorAll('p').find(node=>node.className.includes('board-action-feedback'));
  assert.equal(feedback.textContent,'');assert.equal(address.disabled,false);
  await plug.onclick();
  assert.equal(feedback.textContent,T.addressCheckFailed);
  assert.equal(actions.setupStage,'details');assert.equal(address.value,'replacement.local');
  assert.equal(panel.client.uncertain,false);
}));

test('A failed address preflight retains an editable draft without claiming an uncertain write',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='details';
  const calls=[];actions.hass.callApi=async(_method,_url,input)=>{calls.push(input.action);throw new Error('synthetic');};
  actions.show({type:'form',flow_id:'flow-rejected',step_id:'board',description_placeholders:{configuration_product:'Note'},
    data_schema:[{name:'board_id',default:'TEST-42'},{name:'origin',default:'192.0.2.45'}]},null);
  const dialog=actions.dialog,buttons=dialog.querySelectorAll('button'),fields=dialog.querySelectorAll('input');
  for(const button of [buttons.find(b=>Object.hasOwn(b.dataset,'setupDiscover')),buttons.find(b=>b.textContent===T.next)]){
    await button.onclick();
    assert.equal(actions.dialog,dialog);assert.equal(actions.setupStage,'details');assert.ok(!panel.client.uncertain);
    assert.equal(fields.find(field=>field.maxLength===2048).disabled,false);
    assert.ok(dialog.querySelectorAll('p').some(node=>node.textContent===T.addressCheckFailed));
  }
  assert.deepEqual(calls,['test_address','check_address']);
}));

test('Details Next submits a bare app hostname without secrets and waits for its checked native reply',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const wait=deferred(),calls=[];
  panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return wait.promise;};
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='details';
  actions.show({type:'form',flow_id:'flow-check',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'}]},null);
  const form=actions.dialog.querySelectorAll('form')[0],origin=form.querySelectorAll('input').find(field=>field.maxLength===2048);
  origin.value='vestaboard-7130424b.local';const next=actions.dialog.querySelectorAll('button').find(button=>button.textContent===T.next);
  const operation=next.onclick();assert.equal(actions.setupStage,'details');assert.equal(origin.disabled,true);await next.onclick();assert.equal(calls.length,1);
  assert.equal(calls[0][2].origin,'vestaboard-7130424b.local');assert.equal(calls[0][2].action,'check_address');assert.equal(Object.hasOwn(calls[0][2],'api_key'),false);assert.equal(Object.hasOwn(calls[0][2],'enablement_token'),false);
  wait.resolve({type:'form',flow_id:'flow-check',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://vestaboard-7130424b.local:7000'}],description_placeholders:{tested_origin:origin.value,address_checked_origin:'http://vestaboard-7130424b.local:7000'}});
  await operation;assert.equal(actions.setupStage,'authentication');assert.equal(actions.key.value,'');
}));

test('Failed or mismatched address checks retain Details and never offer activation',()=>dom(()=>{
  for(const invalid of [false,true]){
    const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='details';
    actions.show({type:'form',flow_id:'flow-check',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://board.local:7000'}],
      ...(invalid?{description_placeholders:{address_checked_origin:'http://other.local:7000'}}:{errors:{origin:'address_unreachable'}})},null);
    assert.equal(actions.setupStage,'details');const form=actions.dialog.querySelectorAll('form')[0];assert.ok(!form.querySelectorAll('input').some(field=>field.type==='password'));
    if(!invalid)assert.ok(actions.dialog.querySelectorAll('p').some(node=>node.textContent===T.setupErrors.address_unreachable));
  }
}));

test('Imported valid credentials are not marked unavailable merely because the native form is still busy',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;actions.busy=true;
  actions.show({type:'form',flow_id:'busy-import',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://synthetic.invalid:7000'},{name:'enablement_token',default:'synthetic-token'},{name:'api_key',default:'synthetic-key'}],description_placeholders:{import_ready:'true',import_location:'No Area',address_checked_origin:'http://synthetic.invalid:7000'}},null);
  const [token,key]=actions.secretFields,buttons=actions.dialog.querySelectorAll('button'),copy=buttons.find(button=>button['aria-label']===T.copyKey),download=buttons.find(button=>button['aria-label']===T.downloadKey);
  assert.equal(copy.dataset.setupUnavailable,'false');assert.equal(download.dataset.setupUnavailable,'false');assert.equal(copy.disabled,true);actions.busy=false;actions.syncSetup();assert.equal(copy.disabled,false);assert.equal(download.disabled,false);assert.equal(token.parent.title,undefined);assert.equal(key.parent.parent.title,undefined);actions.close();assert.equal(actions.syncSetup,null);assert.equal(token.value,'');assert.equal(key.value,'');
}));

test('Existing-key authentication retains the token, requires both fields and exposes explicit icon backups',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return {type:'form',flow_id:'flow-auth',step_id:'board'};};
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='authentication';actions.show({type:'form',flow_id:'flow-auth',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://synthetic.invalid:7000'}]},null);
  let buttons=actions.dialog.querySelectorAll('button');
  const [token,key]=actions.secretFields,save=buttons.find(button=>button.className==='primary');
  const warning=actions.dialog.querySelectorAll('p').find(node=>Object.hasOwn(node.dataset,'setupBackupWarning'));assert.equal(warning.hidden,true);assert.equal(warning.textContent,T.keyBackupWarning);
  assert.equal(token.title,T.credentialHelp);assert.equal(key.title,T.credentialHelp);assert.equal(token['aria-description'],T.credentialHelp);
  assert.equal(actions.dialog.querySelectorAll('p').some(node=>node.textContent===T.activationHelp),false);
  // Find the choice by its label text rather than the unrelated polling checkbox.
  const choice=actions.dialog.querySelectorAll('input').find(input=>input.type==='checkbox'&&input.parent.children.some(child=>child.textContent===T.existingKey));
  token.value='synthetic-token';token.oninput();assert.equal(save.disabled,false);
  choice.checked=true;choice.onchange();assert.equal(token.value,'synthetic-token');assert.notEqual(token.parent.hidden,true);assert.equal(key.required,true);assert.equal(token.required,true);assert.equal(save.disabled,true);assert.equal(save.textContent,T.verify);
  const request=token.parent.children.find(child=>Object.hasOwn(child.dataset,'setupTokenRequest'));assert.equal(request['aria-label'],T.requestToken);assert.match(request.innerHTML,/svg/);assert.equal(request.textContent,'');assert.equal(request.target,'_blank');assert.equal(request.rel,'noopener noreferrer');
  buttons=actions.dialog.querySelectorAll('button');const copy=buttons.find(button=>button['aria-label']===T.copyKey),download=buttons.find(button=>button['aria-label']===T.downloadKey);
  assert.equal(copy.disabled,true);assert.equal(download.disabled,true);key.value='synthetic-key';key.oninput();assert.equal(save.disabled,false);assert.equal(copy.disabled,false);assert.equal(download.disabled,false);assert.match(copy.innerHTML,/svg/);
  assert.equal(warning.hidden,false);
  const previous=Object.getOwnPropertyDescriptor(globalThis,'navigator');let copied;
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{clipboard:{writeText:async value=>{copied=value;}}}});
  try{await copy.onclick();assert.equal(copied,'synthetic-key');}finally{if(previous)Object.defineProperty(globalThis,'navigator',previous);else delete globalThis.navigator;}
  const create=URL.createObjectURL,revoke=URL.revokeObjectURL;let file,revoked;
  URL.createObjectURL=blob=>{file=blob;return 'blob:synthetic';};URL.revokeObjectURL=url=>{revoked=url;};
  try{download.onclick();const text=await file.text();assert.ok(text.includes('Format: vestahome.board-configuration\r\nVersion: 1'));assert.ok(text.includes('Enablement Token: synthetic-token'));assert.ok(text.includes('Local API Key: synthetic-key'));assert.equal(revoked,'blob:synthetic');}finally{URL.createObjectURL=create;URL.revokeObjectURL=revoke;}
  key.value='x'.repeat(513);key.oninput();assert.equal(save.disabled,true);assert.equal(copy.disabled,true);key.value='synthetic-key';key.oninput();assert.equal(save.disabled,false);
  token.value='';token.oninput();assert.equal(save.disabled,true);assert.equal(copy.disabled,false);assert.equal(download.disabled,true);assert.deepEqual(calls,[]);
  assert.equal(warning.hidden,true);
  token.value='synthetic-token';choice.checked=false;choice.onchange();assert.equal(key.value,'');assert.equal(token.value,'synthetic-token');assert.equal(key.parent.parent.hidden,true);actions.close();assert.equal(token.value,'');assert.equal(key.value,'');
}));

for(const product of ['Flagship','Note'])for(const keyboard of [false,true])test(product+' inline verification by '+(keyboard?'Enter':'button')+' never repeats activation',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));
  const actions=panel.native,calls=[],origin='http://synthetic.invalid:7000',flow_id='flow-key';
  const generated={type:'form',flow_id,step_id:'activated',description_placeholders:{
    generated_key:'synthetic-key',generated_token:'synthetic-token',configuration_product:product,
    configuration_board_id:'test-board',configuration_name:'Synthetic',configuration_location:'No Area',
    configuration_color:'Black',configuration_endpoint:origin,
  }};
  actions.hass=panel.workspace.hass;actions.setupStage='authentication';
  actions.hass.callApi=async(method,path,input)=>{
    if(method==='DELETE')return;
    calls.push(input);
    return calls.length===1?generated:{...generated,errors:{base:'invalid_auth'}};
  };
  actions.show({type:'form',flow_id,step_id:'board',description_placeholders:{configuration_product:product},
    data_schema:[{name:'board_id',default:'test-board'},{name:'origin',default:origin}]},null);
  const dialog=actions.dialog,initial=actions.key;
  initial.value='synthetic-token';initial.oninput();
  const primary=()=>dialog.querySelectorAll('button').find(button=>button.className==='primary');
  await primary().onclick();
  assert.equal(initial.value,'');assert.equal(calls.length,1);assert.equal(calls[0].enablement_token,'synthetic-token');
  assert.equal(actions.dialog,dialog);assert.equal(actions.setupStage,'authentication');
  assert.ok(dialog.querySelectorAll('p').some(node=>node.textContent===origin));
  assert.ok(dialog.querySelectorAll('p').some(node=>node.textContent===T.keyBackupWarning&&!node.hidden));
  assert.ok(dialog.querySelectorAll('div').some(node=>node.className==='board-setup-identity'&&node.children.length===1));
  const choices=dialog.querySelectorAll('input').filter(input=>input.type==='checkbox');
  assert.equal(choices.length,1);
  const [existing]=choices;
  assert.equal(existing.disabled,true);assert.equal(existing.checked,false);
  const [token,key]=actions.secretFields;
  assert.equal(actions.key,key);
  for(const input of [token,key]){
    assert.equal(input.readOnly,true);assert.equal(input.disabled,true);assert.equal(input.type,'password');
  }
  const [copy,download]=key.parent.querySelectorAll('button');
  assert.equal(copy['aria-label'],T.copyKey);assert.equal(download['aria-label'],T.downloadKey);
  for(const button of [copy,download]){
    assert.equal(button.disabled,false);assert.match(button.innerHTML,/svg/);assert.equal(button.textContent,'');
  }
  const save=primary();
  assert.equal(save.textContent,T.verify);assert.equal(save.disabled,false);
  const create=URL.createObjectURL,revoke=URL.revokeObjectURL;let file;
  URL.createObjectURL=blob=>{file=blob;return 'blob:synthetic';};URL.revokeObjectURL=()=>{};
  try{
    if(!keyboard){
      download.onclick();const text=await file.text();
      assert.ok(text.includes('Product: '+product));
      assert.ok(text.includes('Enablement Token: synthetic-token'));
      assert.ok(text.includes('Local API Key: synthetic-key'));
    }
  }finally{URL.createObjectURL=create;URL.revokeObjectURL=revoke;}
  if(keyboard)await dialog.querySelectorAll('form')[0].onsubmit({preventDefault(){}});
  else await save.onclick();
  assert.deepEqual(calls.slice(1),[{action:'verify'}]);
  assert.equal(token.value,'');assert.equal(key.value,'');
  assert.equal(actions.key.value,'synthetic-key');assert.equal(primary().disabled,false);
  assert.ok(dialog.querySelectorAll('p').some(node=>node.textContent===T.verificationFailed));
  save.onclick();assert.equal(calls.length,2,'Retired verification cannot act on a replacement form');
  const recovered=actions.secretFields;
  actions.close();assert.equal(actions.key,null);assert.ok(recovered.every(input=>input.value===''));
}));

test('Configuration picker filters files and opens only prefilled authentication after native import validation',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[],actions=panel.native;
  const text=configurationFile({'Name':'Imported','Board ID':'synthetic-board-id','Bit':'Heart','Location':'Living room','Product':'Flagship','Color':'White','API':'Local','Endpoint':'http://board.local:7000','Enablement Token':'synthetic-token','Local API Key':'synthetic-key'});
  const noteValues={'Name':'Imported','Board ID':'synthetic-board-id','Bit':'Heart','Location':'Living room','Product':'Note','Color':'White','API':'Local','Endpoint':'http://board.local:7000','Enablement Token':'synthetic-token','Local API Key':'synthetic-key'};
  assert.equal(configurationFile(noteValues),text.replace('Version: 1','Version: 2').replace('Product: Flagship','Product: Note'));
  assert.throws(()=>configurationFile({...noteValues,Bit:'Degree'}));
  panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return args[2].next_step_id?{type:'form',flow_id:'flow-import',step_id:'import_configuration'}:{type:'form',flow_id:'flow-import',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://board.local:7000'},{name:'name',default:'Imported'},{name:'api_key',default:'synthetic-key'},{name:'enablement_token',default:'synthetic-token'}],description_placeholders:{address_checked_origin:'http://board.local:7000',import_ready:'true',import_location:'Living room'}};};
  actions.hass=panel.workspace.hass;actions.show({type:'menu',flow_id:'flow-import',step_id:'user',menu_options:['board','playground','import_configuration']},null);
  const file=actions.dialog.querySelectorAll('input').find(node=>node.type==='file');assert.equal(file.accept,'.vestahome');
  file.files=[{name:'board.vestahome',size:new TextEncoder().encode(text).length,arrayBuffer:async()=>new TextEncoder().encode(text).buffer}];
  await file.onchange();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(calls.length,2);assert.equal(calls[1][2].configuration_file,text);assert.equal(actions.setupStage,'authentication');assert.equal(actions.setupExisting,true);
  assert.deepEqual(actions.secretFields.map(field=>field.value),['synthetic-token','synthetic-key']);assert.equal(actions.pendingImport,null);
  assert.equal(actions.dialog.querySelectorAll('button').find(button=>button.className==='primary').textContent,T.verify);
  const fields=actions.secretFields;actions.close();assert.ok(fields.every(field=>field.value===''));
}));

test('Cancelling the file picker keeps Add Board open and stops native cancel bubbling',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;actions.show({type:'menu',flow_id:'flow-import',step_id:'user',menu_options:['board','playground','import_configuration']},null);
  const dialog=actions.dialog,file=dialog.querySelectorAll('input').find(node=>node.type==='file');let stopped=0;
  file.oncancel({stopPropagation(){stopped++;}});assert.equal(stopped,1);assert.equal(actions.dialog,dialog);assert.equal(dialog.open,true);assert.equal(file.value,'');
}));

test('Closed configuration pickers cannot submit a late private file read',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native,calls=[],wait=deferred();
  panel.workspace.hass.callApi=async(...args)=>calls.push(args);actions.hass=panel.workspace.hass;actions.show({type:'menu',flow_id:'flow-import',step_id:'user',menu_options:['board','playground','import_configuration']},null);
  const file=actions.dialog.querySelectorAll('input').find(node=>node.type==='file');file.files=[{name:'board.vestahome',size:100,arrayBuffer:()=>wait.promise}];
  const reading=file.onchange();actions.close();wait.resolve(new TextEncoder().encode('private synthetic file').buffer);await reading;
  assert.equal(calls.filter(call=>call[0]==='POST').length,0);assert.equal(actions.pendingImport,null);
}));

test('Uncertain activation aborts the wizard and blocks further changes until refresh',()=>dom(()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;actions.show({type:'abort',reason:'activation_uncertain'},null);
  assert.equal(actions.dialog,null);assert.equal(panel.client.uncertain,true);assert.equal(nodes.get('[data-board-error]').textContent,T.activationUnknown);
}));

test('Setup field failures return to editable details and unknown error codes are never echoed',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='authentication';actions.setupExisting=true;
  actions.show({type:'form',flow_id:'flow-error',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://synthetic.invalid'}],errors:{area_id:'invalid_area'}},null);
  const form=actions.dialog.querySelectorAll('form')[0];assert.equal(form.hidden,false);assert.ok(!form.querySelectorAll('input').some(field=>field.type==='password'));assert.equal(form.querySelectorAll('select')[0]['aria-invalid'],'true');assert.ok(actions.dialog.querySelectorAll('p').some(node=>node.textContent===T.setupErrors.invalid_area));
  actions.show({type:'form',flow_id:'flow-error',step_id:'board',errors:{base:'__proto__'}},null);assert.ok(actions.dialog.querySelectorAll('p').some(node=>node.textContent===T.setupFailed));
}));

test('Appearance samples render their label on the board using logical glyphs',()=>dom(()=>{
  assert.equal(T.save,'save board');
  const {panel}=fixture(),painted=[];panel.workspace.capabilities.glyphs=Object.fromEntries([...'BLACKWHITE'].map(character=>[character,character]));panel.workspace.libraryPanel.renderer=(_visual,bits)=>painted.push(bits);
  panel.thumbnail('Black',null,'Black',true);panel.thumbnail('White',null,'White',true);assert.equal(painted[0].slice(8,13).join(''),'BLACK');assert.equal(painted[1].slice(8,13).join(''),'WHITE');
}));

test('Unknown native flow forms are closed, redacted and never submitted',()=>dom(async()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return {type:'form',flow_id:'flow-a',step_id:'unsupported-private'};};await panel.native.begin();assert.equal(panel.native.dialog,null);assert.equal(calls.length,2);assert.equal(calls[1][0],'DELETE');assert.ok(!nodes.get('[data-board-error]').textContent.includes('unsupported-private'));
}));

test('An interrupted registry-only Note edit reviews the exact proposed name before Finish',()=>dom(async()=>{
  const {panel,nodes}=fixture(),requested={preferred_entry_id:null,boards:[],note_name:'Office display'};
  const recovery={can_finish:true,requested};
  panel.adopt(boardManagementSnapshot(snapshot({recovery})));
  const items=nodes.get('[data-board-recovery]').querySelectorAll('li');
  assert.deepEqual([...items].map(item=>item.textContent),['Playground Assistant Note · Office display']);
  for(const note_name of ['',null,'Changed\nname']){
    assert.throws(()=>boardManagementSnapshot(snapshot({recovery:{...recovery,requested:{...requested,note_name}}})));
  }
}));

test('Note profile recovery shows the recorded appearance and native room, then reads back without replaying the edit',()=>dom(async()=>{
  const {panel,nodes}=fixture(),hass=panel.workspace.hass,calls=[];
  const profile={appearance:'White',area_id:'living'};
  const requested={preferred_entry_id:VIRTUAL_NOTE_STARTUP_ENTRY_ID,boards:[],note:profile};
  const recovery={can_finish:true,requested};
  assert.throws(()=>boardManagementSnapshot(snapshot({recovery:{...recovery,requested:{...requested,note:{...profile,frame:{}}}}})));
  hass.user={id:'admin',is_admin:true};
  hass.callWS=async command=>{
    calls.push(command.action);
    if(command.action==='finish'){
      assert.deepEqual(JSON.parse(command.settings),{baseline:'a'.repeat(64),confirm:true});
      return snapshot();
    }
    if(calls.length===1)return {boards:snapshot({recovery}),note:noteMetadata()};
    return {boards:snapshot({preferred_entry_id:VIRTUAL_NOTE_STARTUP_ENTRY_ID}),note:noteMetadata({revision:1,profile})};
  };
  panel.client=new BoardSettingsClient(()=>hass);
  panel.confirm=async()=>true;
  await panel.open();
  assert.equal(panel.client.uncertain,true);
  const item=nodes.get('[data-board-recovery]').querySelectorAll('li')[0];
  assert.match(item.textContent,/Playground Assistant Note.*White.*Living room.*Startup default/);
  await panel.recover(false);
  assert.deepEqual(calls,['read_workspace','finish','read_workspace']);
  assert.equal(panel.client.uncertain,false);
  assert.equal(panel.fields.get(VIRTUAL_NOTE_WORKSPACE_TARGET_ID).area.value,'living');
  assert.equal(panel.inputs.get(VIRTUAL_NOTE_WORKSPACE_TARGET_ID).value,'White');
}));

test('Recovery confirmation cannot act on replacement metadata; accepted recovery sends its displayed baseline',()=>dom(async()=>{
  const {panel}=fixture(),recovery={can_finish:true,requested:{preferred_entry_id:null,boards:[]}};panel.adopt(boardManagementSnapshot(snapshot({recovery})));panel.client.uncertain=true;const calls=[],wait=deferred();panel.confirm=()=>wait.promise;panel.client.recover=async(...args)=>{calls.push(args);return boardManagementSnapshot(snapshot());};
  const pending=panel.recover(true);panel.snapshot=boardManagementSnapshot(snapshot({baseline:'b'.repeat(64),recovery}));wait.resolve(true);await pending;assert.equal(calls.length,0);panel.confirm=async()=>true;await panel.recover(true);assert.deepEqual(calls,[['b'.repeat(64),true]]);
}));
