import test from 'node:test';
import assert from 'node:assert/strict';
import {boardManagementSnapshot,BoardSettingsClient} from '../../custom_components/vestahome/frontend/board-settings-client.js';
import {BoardSettingsPanel,boardIdentityPreview} from '../../custom_components/vestahome/frontend/board-settings-panel.js';
import {BoardNativeActions} from '../../custom_components/vestahome/frontend/board-native-actions.js';
import {BOARD_TEXT as T} from '../../custom_components/vestahome/frontend/board-management-text.js';
import {UI_LABELS as P} from '../../custom_components/vestahome/frontend/shared-labels.js';
import {configurationFile} from '../../custom_components/vestahome/frontend/board-configuration-file.js';
import {PlaygroundRoomSetup} from '../../custom_components/vestahome/frontend/playground-room-setup.js';

const row=(virtual=false)=>({entry_id:virtual?'playground':'physical',name:virtual?'Playground':'Physical',virtual,device_id:virtual?'device-p':'device-a',area_id:null,polling:!virtual,available:true,appearance:'Black'});
const snapshot=(extra={})=>({version:2,revision:'0',baseline:'a'.repeat(64),preferred_entry_id:null,boards:[row(),row(true)],areas:[{area_id:'living',name:'Living room'}],recovery:null,...extra});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};

test('Decorative board identity previews center names, place location below and mark overflow',()=>{
  const glyphs=Object.fromEntries([...'ABCDEFGHIJKLMNOPQRSTUVWXYZ: .?'].map(character=>[character,character===' '?'Blank':character]));
  const bits=boardIdentityPreview('Kitchen board','Kitchen',glyphs);assert.equal(bits.length,132);
  assert.equal(bits.slice(48,61).join(''),'KITCHENBlankBOARD');assert.equal(bits.slice(110,127).join(''),'LOCATION:BlankKITCHEN');
  const long=boardIdentityPreview('A'.repeat(200),'B'.repeat(200),glyphs);assert.equal(long.length,132);assert.deepEqual(long.slice(-3),['.','.','.']);assert.ok(long.includes('.'));
  const note=boardIdentityPreview('Desk Note','Library',glyphs,'Note');
  assert.equal(note.length,45);
  assert.equal(note.slice(3,12).join(''),'DESKBlankNOTE');
  assert.deepEqual(note.slice(30,33),['R','Y','Blank']);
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
  remove(){this.removed=true;}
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
  panel.workspace={isConnected:true,hass:{connection:{}},entryId:'physical',draft:{cells:['A']},capabilities:{display:{},boards:[]},shadowRoot:new Element(),libraryPanel:{renderer(){}},update(){},renderPreview(){},applyBoardAppearance(){},stopPreview(){},stopCurrentMotion(){},startCurrentMotion(){}};
  panel.native=new BoardNativeActions(panel);return {panel,nodes};
}

test('Playground Assistant Note Settings renders its title and room without using the published frame',()=>dom(()=>{
  const {panel}=fixture();
  panel.snapshot={areas:[{area_id:'office',name:'Office'}]};
  panel.workspace.capabilities.glyphs=Object.fromEntries([...'ABCDEFGHIJKLMNOPQRSTUVWXYZ: .?'].map(letter=>[letter,letter===' '?'Blank':letter]));
  panel.workspace.capabilities.display=panel.workspace.capabilities.glyphs;
  panel.note={snapshot:{profile:{area_id:'office',appearance:'White'},visible:true,bits:Array(45).fill('X')}};
  const preview=panel.noteCard().children[1];
  const lines=Array.from({length:3},(_,row)=>preview.children.slice(row*15,row*15+15).map(cell=>cell.textContent||' ').join('').trim());
  assert.equal(preview.dataset.finish,'White');
  assert.equal(preview.children.length,45);
  assert.deepEqual(lines,['PLAYGROUND','ASSISTANT NOTE','OFFICE']);
}));

test('Combined codec freezes native metadata, Areas and recovery; unknown or malformed authority is refused',()=>{
  const good=boardManagementSnapshot(snapshot());assert.ok(Object.isFrozen(good.boards[0]));assert.ok(Object.isFrozen(good.areas[0]));
  const requested={preferred_entry_id:'physical',boards:[Object.fromEntries(Object.entries(row()).filter(([key])=>key!=='available'))]};
  assert.ok(Object.isFrozen(boardManagementSnapshot(snapshot({recovery:{can_finish:true,requested}})).recovery.requested.boards));
  for(const value of [snapshot({baseline:'x'}),snapshot({api_key:'private'}),snapshot({areas:[{area_id:'living',name:'A',extra:1}]}),snapshot({boards:[{...row(),polling:1}]}),snapshot({boards:[{...row(),device_id:null,area_id:'living'}]}),snapshot({boards:[{...row(),api_key:'private'}]}),snapshot({recovery:{can_finish:'yes',requested}}),snapshot({recovery:{can_finish:true,requested:{...requested,boards:[...requested.boards,...requested.boards]}}})])assert.throws(()=>boardManagementSnapshot(value));
});

test('Combined client routes only management commands and recovery requires an explicit recorded baseline',async()=>{
  const calls=[],hass={connection:{},user:{id:'admin',is_admin:true},callWS:async command=>{calls.push(command);return snapshot();}},client=new BoardSettingsClient(()=>hass,{management:true});
  await client.read();await client.save({baseline:'a'.repeat(64)});await client.recover('b'.repeat(64),true);
  assert.deepEqual(calls.map(call=>[call.type,call.action]),[['vestahome/board_management','read'],['vestahome/board_management','save'],['vestahome/board_management','keep_current']]);
  assert.deepEqual(JSON.parse(calls[2].settings),{baseline:'b'.repeat(64),confirm:true});
  hass.callWS=async()=>{throw {code:'board_settings_changed',message:'private'};};await assert.rejects(client.save({}));assert.equal(client.uncertain,true);assert.equal(calls.length,3);
});

test('Recovery snapshot keeps Save blocked until an authoritative review is completed',async()=>{
  let reply=snapshot({recovery:{can_finish:false,requested:{preferred_entry_id:null,boards:[]}}});
  const client=new BoardSettingsClient(()=>({connection,user:{id:'admin',is_admin:true},callWS:async()=>reply}),{management:true}),connection={};
  await client.read();assert.equal(client.uncertain,true);await assert.rejects(client.save({}));reply=snapshot();await client.recover(reply.baseline,true);assert.equal(client.uncertain,false);
});

test('Settings retain the Assistant name on open, cancel and explicit Save without changing the native before-image',()=>dom(async()=>{
  const {panel,nodes}=fixture();panel.workspace.entryId='playground';panel.workspace.name=new Element();panel.adopt(boardManagementSnapshot(snapshot()));
  assert.equal(nodes.get('[data-board-rows]').children[1].children[0].children[0].textContent,'Playground Assistant');
  assert.equal(panel.workspace.name.textContent,'Playground Assistant');assert.equal(panel.workspace.capabilities.boards[1].name,'Playground Assistant');
  assert.equal(panel.fields.get('playground').name.value,'Playground Assistant');assert.equal(panel.fields.get('playground').name.readOnly,true);
  assert.equal(panel.snapshot.boards[1].name,'Playground');assert.equal(panel.dirty(),false);
  panel.editing='playground';panel.cancelEditor();assert.equal(panel.fields.get('playground').name.value,'Playground Assistant');
  let saved;panel.client.save=async draft=>{saved=draft;return boardManagementSnapshot(snapshot());};await panel.save();
  assert.equal(saved.native_before[1].name,'Playground');assert.equal(saved.native_after[1].name,'Playground Assistant');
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
  input.value='http://synthetic.invalid';panel.workspace.hass.callWS=async()=>({});await panel.checkAddress(board,input.value,feedback);
  assert.match(feedback.className,/success/);assert.equal(feedback.role,'status');assert.ok(feedback.textContent);
  panel.workspace.hass.callWS=async()=>{throw Error('synthetic failure');};await panel.checkAddress(board,input.value,feedback);
  assert.match(feedback.className,/error/);assert.equal(feedback.role,'alert');assert.equal(input['aria-invalid'],'true');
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

test('Settings board saving keeps the footer silent and retains uncertain-outcome recovery',()=>dom(async()=>{
  const {panel,nodes}=fixture(),save=deferred();panel.adopt(boardManagementSnapshot(snapshot()));panel.client.save=()=>save.promise;
  const work=panel.save();
  assert.equal(panel.busy,true);assert.equal(nodes.get('[data-board-status]').textContent,'');
  save.reject(Error('synthetic lost reply'));await work;
  assert.equal(panel.client.uncertain,true);assert.ok(nodes.get('[data-board-error]').textContent);
  assert.equal(nodes.get('[data-board-status]').textContent,'');
}));

test('Physical Board hide and show lost replies are resolved by a read, for both products',()=>dom(async()=>{
  for(const product of ['Flagship','Note']){
    const {panel,nodes}=fixture(),calls=[];
    let visible=true,revision=0;
    const current=()=>snapshot({revision:String(revision),boards:[{...row(),...(product==='Note'?{product}:{}),visible},row(true)]});
    const hass=panel.workspace.hass;hass.user={id:'admin',is_admin:true};
    hass.callWS=async command=>{
      calls.push(command.action);
      if(command.action==='read_workspace')return {boards:current(),note:null};
      assert.equal(command.action,'save');
      const draft=JSON.parse(command.settings);
      assert.equal(draft.revision,String(revision));
      visible=!draft.hidden_entry_ids.includes('physical');revision++;
      throw Error('synthetic reply lost after commit');
    };
    panel.client=new BoardSettingsClient(()=>hass,{management:true});
    panel.adopt(boardManagementSnapshot(current()));
    for(const requested of [false,true]){
      const card=nodes.get('[data-board-rows]').children[0];
      const button=card.querySelectorAll('button').find(candidate=>candidate.title===(requested?'show':'hide'));
      assert.ok(button);
      await button.onclick();
      assert.equal(panel.client.uncertain,true);
      assert.equal(panel.snapshot.boards[0].visible,!requested);
      assert.equal(panel.canNativeAction(),false);
      await panel.open();
      assert.equal(panel.client.uncertain,false);
      assert.equal(panel.snapshot.boards[0].visible,requested);
    }
    assert.deepEqual(calls,['save','read_workspace','save','read_workspace']);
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
  workspace.applyPhysicalNoteMetadata=verified=>{workspace.capabilities.note_boards=verified.boards.filter(board=>board.product==='Note');};
  workspace.updatePicker=()=>seen.push(workspace.capabilities.note_boards.map(board=>board.name));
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
    await Promise.resolve();const review=actions.roomReview,area=actions.dialog.querySelectorAll('select')[0],verify=actions.dialog.querySelectorAll('button').find(button=>button.className==='primary');
    assert.equal(review.host.tagName,'p');assert.equal(review.select,area);assert.equal(area.value,'');assert.equal(verify.disabled,true);assert.equal(panel.workspace.shadowRoot.querySelectorAll('dialog').length,1);
    area.value=incoming==='Unknown room'?'':'living';area.emit('change');assert.equal(verify.disabled,false);assert.equal(actions.roomReview,null);assert.equal(review.host.removed,true);if(!area.value)assert.equal(actions.configurationMetadata().Location,'No Area');actions.close();
  }
}));

test('Explicit No room works without rooms; obsolete inline changes cannot admit a flow and cancellation clears transient credentials',()=>dom(async()=>{
  for(const mode of ['empty','obsolete']){
    const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot({areas:mode==='empty'?[]:[{area_id:'living',name:'Living room'}]})));const actions=panel.native,calls=[];actions.hass=panel.workspace.hass;actions.hass.callApi=async(...args)=>calls.push(args);
    actions.show({type:'form',flow_id:'held-room',step_id:'board',data_schema:[{name:'board_id',default:'SYNTHETIC'},{name:'origin',default:'http://synthetic.invalid'},{name:'api_key',default:'synthetic-key'},{name:'enablement_token',default:'synthetic-token'}],description_placeholders:{address_checked_origin:'http://synthetic.invalid',import_ready:'true',import_location:'Missing room'}},null);
    await Promise.resolve();const review=actions.roomReview,credentials=[...actions.secretFields],verify=actions.dialog.querySelectorAll('button').find(button=>button.className==='primary');
    if(mode==='empty'){assert.equal(verify.disabled,true);assert.ok(review.host.textContent.includes(T.reconcileRoomEmpty));review.select.value='';review.select.emit('change');assert.equal(verify.disabled,false);}else{panel.snapshot={...panel.snapshot};review.select.value='living';review.select.emit('change');assert.equal(verify.disabled,true);assert.deepEqual(calls,[]);}
    actions.close();assert.equal(actions.roomReview,null);assert.equal(review.host.removed,true);assert.ok(credentials.every(field=>field.value===''));assert.deepEqual(calls,[['DELETE','config/config_entries/flow/held-room']]);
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
    const area=actions.roomReview.select;
    assert.equal(verify().disabled,true);
    area.value='';area.emit('change');
    assert.equal(verify().disabled,false);
    await verify().onclick();
    assert.equal(calls[0][2].area_id,'');
    assert.equal(calls[0][2].area_reviewed,true);
    assert.equal(actions.roomReview,null);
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
    panel.client=new BoardSettingsClient(()=>hass,{management:true});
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

test('First-use Playground room choice stays inline and never assigns before an explicit dropdown choice',()=>dom(async()=>{
  const {panel}=fixture(),workspace=panel.workspace,calls=[],host=new Element('form');
  workspace.capabilities.boards=[{virtual:true,room_setup_required:true}];workspace.hasAttribute=()=>true;
  const pending=()=>({version:1,required:true,entry_id:'playground',review:'b'.repeat(64),settings:snapshot()});
  workspace.hass.callWS=async command=>{calls.push(command);return command.action==='read'?pending():{version:1,required:false,entry_id:null,review:null,settings:snapshot()};};
  const setup=new PlaygroundRoomSetup(workspace);await setup.check();assert.equal(setup.section,undefined);assert.equal(calls.length,1);
  workspace.nativeRoomRefresh={apply:()=>setup.mount(host)};
  setup.mount(host);assert.equal(setup.section.tagName,'section');assert.equal(workspace.shadowRoot.querySelectorAll('dialog').length,0);assert.equal(setup.saveButton,undefined);
  assert.equal(calls.length,1);setup.select.value='';await setup.select.onchange();assert.equal(calls.length,2);assert.equal(JSON.parse(calls[1].settings).area_id,null);assert.equal(setup.section,null);assert.equal(workspace.capabilities.boards[0].room_setup_required,undefined);
}));

test('Inline Playground room uncertainty requires fresh read and retired controls cannot replay or assign',()=>dom(async()=>{
  const {panel}=fixture(),workspace=panel.workspace,host=new Element('form'),calls=[];workspace.capabilities.boards=[{virtual:true,room_setup_required:true}];
  const pending={version:1,required:true,entry_id:'playground',review:'c'.repeat(64),settings:snapshot()};
  workspace.hass.callWS=async command=>{calls.push(command);if(command.action==='assign')throw Error('lost reply');return pending;};
  const setup=new PlaygroundRoomSetup(workspace);setup.mount(host);await setup.task;const retired=setup.select;retired.value='living';await retired.onchange();
  assert.equal(setup.client.uncertain,true);assert.equal(retired.disabled,true);await retired.onchange();assert.equal(calls.filter(row=>row.action==='assign').length,1);
  await setup.read();assert.equal(setup.client.uncertain,false);setup.registryChanged();await setup.select.onchange();assert.equal(calls.filter(row=>row.action==='assign').length,1);
  setup.unmount();await retired.onchange();assert.equal(calls.filter(row=>row.action==='assign').length,1);assert.equal(setup.section,null);
}));

test('A retired inline room read cannot block or repaint its replacement and no write is replayed',()=>dom(async()=>{
  const {panel}=fixture(),workspace=panel.workspace,old=deferred(),replacement=deferred(),calls=[];
  workspace.capabilities.boards=[{virtual:true,room_setup_required:true}];
  const pending={version:1,required:true,entry_id:'playground',review:'d'.repeat(64),settings:snapshot()};
  workspace.hass.callWS=command=>{calls.push(command);return calls.length===1?old.promise:replacement.promise;};
  const setup=new PlaygroundRoomSetup(workspace);setup.mount(new Element('form'));const retired=setup.task;setup.unmount();
  setup.mount(new Element('form'));const active=setup.task;assert.notEqual(active,retired);assert.equal(calls.length,2);
  old.resolve(pending);await retired;assert.equal(setup.task,active);assert.equal(setup.section,null);
  replacement.resolve(pending);await active;assert.equal(setup.section.tagName,'section');assert.equal(calls.filter(row=>row.action==='assign').length,0);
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
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>{calls.push(args);const input=args[2];return input.action==='check_address'?{type:'form',flow_id:'flow-a',step_id:'board',data_schema:Object.entries(input).map(([name,value])=>({name,default:value})),description_placeholders:{address_checked_origin:input.origin}}:{type:'create_entry'};};panel.open=async()=>{};
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.show({type:'form',flow_id:'flow-a',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://synthetic.invalid'}]},null);
  const dialog=actions.dialog,buttons=dialog.querySelectorAll('button'),form=dialog.querySelectorAll('form')[0],local=buttons.find(button=>button.textContent===T.localApi),back=buttons.find(button=>button.textContent===T.back);
  assert.equal(T.back,'back');assert.equal(T.next,'next');assert.equal(form.hidden,true);assert.equal(buttons.find(button=>button.dataset.setupUnavailable==='true').disabled,true);local.onclick();assert.equal(form.children[0].hidden,false);assert.equal(form.children[1].hidden,true);assert.deepEqual(calls,[]);
  const next=buttons.find(button=>button.textContent===T.next),name=form.querySelectorAll('input').find(field=>field.maxLength===256);name.value='Studio';
  await next.onclick();assert.equal(actions.setupStage,'authentication');assert.equal(calls[0][2].action,'check_address');assert.equal(calls[0][2].name,'Studio');
  actions.key.value='throw-away-synthetic';actions.dialog.querySelectorAll('button').find(button=>button.textContent===T.back).onclick();assert.equal(actions.key.value,'');assert.equal(actions.setupStage,'details');
  await actions.dialog.querySelectorAll('button').find(button=>button.textContent===T.next).onclick();assert.equal(calls.length,2);
  const current=actions.dialog.querySelectorAll('form')[0],existing=current.children[1].querySelectorAll('input').find(field=>field.type==='checkbox');
  existing.checked=true;existing.onchange();actions.secretFields[0].value='synthetic-token';actions.key.value='explicit-synthetic';await actions.dialog.querySelectorAll('button').find(button=>button.className==='primary').onclick();assert.deepEqual(calls[2],['POST','config/config_entries/flow/flow-a',{origin:'http://synthetic.invalid',name:'Studio',appearance:'Black',special_bit:'Heart',area_id:'',polling:true,board_id:'SYNTHETIC-BOARD-ID',enablement_token:'synthetic-token',api_key:'explicit-synthetic'}]);assert.equal(actions.key,null);
}));

test('Authentication labels and setup errors use the generated AppText pin',()=>{
  const labels={
    authentication:'SetupAuthenticationHeading',existingKey:'SetupExistingKeyChoice',
    token:'SetupEmailedToken',requestToken:'SetupRequestToken',enable:'SetupActivate',
    verify:'SetupValidateAndSave',newKey:'ApiKeyLabel',key:'ApiKeyLabel',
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

test('Details Next submits a bare app hostname without secrets and waits for its checked native reply',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const wait=deferred(),calls=[];
  panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return wait.promise;};
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='details';
  actions.show({type:'form',flow_id:'flow-check',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'}]},null);
  const form=actions.dialog.querySelectorAll('form')[0],origin=form.querySelectorAll('input').find(field=>field.maxLength===2048);
  origin.value='vestaboard-7130424b.local';const next=actions.dialog.querySelectorAll('button').find(button=>button.textContent===T.next);
  const operation=next.onclick();assert.equal(actions.setupStage,'details');assert.equal(origin.disabled,true);await next.onclick();assert.equal(calls.length,1);
  assert.equal(calls[0][2].origin,'vestaboard-7130424b.local');assert.equal(calls[0][2].action,'check_address');assert.equal(Object.hasOwn(calls[0][2],'api_key'),false);assert.equal(Object.hasOwn(calls[0][2],'enablement_token'),false);
  wait.resolve({type:'form',flow_id:'flow-check',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://vestaboard-7130424b.local:7000'}],description_placeholders:{address_checked_origin:'http://vestaboard-7130424b.local:7000'}});
  await operation;assert.equal(actions.setupStage,'authentication');assert.equal(actions.key.value,'');
}));

test('Failed or mismatched address checks retain Details and never offer activation',()=>dom(()=>{
  for(const invalid of [false,true]){
    const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='details';
    actions.show({type:'form',flow_id:'flow-check',step_id:'board',data_schema:[{name:'board_id',default:'synthetic-board-id'},{name:'origin',default:'http://board.local:7000'}],
      ...(invalid?{description_placeholders:{address_checked_origin:'http://other.local:7000'}}:{errors:{origin:'address_unreachable'}})},null);
    assert.equal(actions.setupStage,'details');const form=actions.dialog.querySelectorAll('form')[0];assert.equal(form.children[1].hidden,true);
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

test('Newly activated keys require backup acknowledgement and are cleared on close',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;
  actions.show({type:'form',flow_id:'flow-key',step_id:'activated',description_placeholders:{generated_key:'new-synthetic-key'}},null);
  const key=actions.key,save=actions.dialog.querySelectorAll('button').find(button=>button.textContent===T.verify),confirm=actions.dialog.querySelectorAll('input').find(input=>input.type==='checkbox');
  assert.equal(key.readOnly,true);assert.equal(key.type,'password');assert.equal(save.disabled,true);confirm.checked=true;confirm.onchange();assert.equal(save.disabled,false);actions.close();assert.equal(key.value,'');assert.equal(actions.key,null);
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
  const form=actions.dialog.querySelectorAll('form')[0];assert.equal(form.children[0].hidden,false);assert.equal(form.children[1].hidden,true);assert.equal(form.querySelectorAll('select')[0]['aria-invalid'],'true');assert.ok(actions.dialog.querySelectorAll('p').some(node=>node.textContent===T.setupErrors.invalid_area));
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

test('Recovery confirmation cannot act on replacement metadata; accepted recovery sends its displayed baseline',()=>dom(async()=>{
  const {panel}=fixture(),recovery={can_finish:true,requested:{preferred_entry_id:null,boards:[]}};panel.adopt(boardManagementSnapshot(snapshot({recovery})));panel.client.uncertain=true;const calls=[],wait=deferred();panel.confirm=()=>wait.promise;panel.client.recover=async(...args)=>{calls.push(args);return boardManagementSnapshot(snapshot());};
  const pending=panel.recover(true);panel.snapshot=boardManagementSnapshot(snapshot({baseline:'b'.repeat(64),recovery}));wait.resolve(true);await pending;assert.equal(calls.length,0);panel.confirm=async()=>true;await panel.recover(true);assert.deepEqual(calls,[['b'.repeat(64),true]]);
}));
