import test from 'node:test';
import assert from 'node:assert/strict';
import {boardManagementSnapshot,BoardSettingsClient} from '../custom_components/vestahome/frontend/board-settings-client.js';
import {BoardSettingsPanel,boardIdentityPreview} from '../custom_components/vestahome/frontend/board-settings-panel.js';
import {BoardNativeActions} from '../custom_components/vestahome/frontend/board-native-actions.js';
import {BOARD_TEXT as T} from '../custom_components/vestahome/frontend/board-management-text.js';

const row=(virtual=false)=>({entry_id:virtual?'playground':'physical',name:virtual?'Playground':'Physical',virtual,device_id:virtual?'device-p':'device-a',area_id:null,polling:!virtual,available:true,appearance:'Black'});
const snapshot=(extra={})=>({version:2,revision:'0',baseline:'a'.repeat(64),preferred_entry_id:null,boards:[row(),row(true)],areas:[{area_id:'living',name:'Living room'}],recovery:null,...extra});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};

test('Decorative board identity previews center names, place location below and mark overflow',()=>{
  const glyphs=Object.fromEntries([...'ABCDEFGHIJKLMNOPQRSTUVWXYZ: .?'].map(character=>[character,character===' '?'Blank':character]));
  const bits=boardIdentityPreview('Kitchen board','Kitchen',glyphs);assert.equal(bits.length,132);
  assert.equal(bits.slice(48,61).join(''),'KITCHENBlankBOARD');assert.equal(bits.slice(110,127).join(''),'LOCATION:BlankKITCHEN');
  const long=boardIdentityPreview('A'.repeat(200),'B'.repeat(200),glyphs);assert.equal(long.length,132);assert.deepEqual(long.slice(-3),['.','.','.']);assert.ok(long.includes('.'));
});
class Element {
  constructor(tag='div'){this.tagName=tag;this.children=[];this.dataset={};this.classList={add(){}};this.value='';this.textContent='';this.open=false;}
  append(...nodes){for(const node of nodes){node.parent=this;this.children.push(node);}}
  insertBefore(node,before){node.parent=this;const index=this.children.indexOf(before);this.children.splice(index<0?this.children.length:index,0,node);}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(name,value){this[name]=value;}
  querySelector(){return null;}
  querySelectorAll(selector){const all=this.children.flatMap(child=>[child,...child.querySelectorAll('*')]);return selector==='*'?all:all.filter(child=>child.tagName===selector);}
  addEventListener(){}
  showModal(){this.open=true;}
  close(){this.open=false;this.onclose?.();}
  remove(){this.removed=true;}
  focus(){this.focused=true;}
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
  Object.assign(panel,{generation:0,busy:false,inputs:new Map(),fields:new Map(),client:{uncertain:false},settings:{dialog:{open:true},current:{finish:'Black'}},host:new Element(),q:key=>nodes.get(key)});
  panel.workspace={isConnected:true,hass:{connection:{}},entryId:'physical',draft:{cells:['A']},capabilities:{display:{},boards:[]},shadowRoot:new Element(),libraryPanel:{renderer(){}},update(){},renderPreview(){},applyBoardAppearance(){},stopPreview(){},stopCurrentMotion(){},startCurrentMotion(){}};
  panel.native=new BoardNativeActions(panel);return {panel,nodes};
}

test('Combined codec freezes native metadata, Areas and recovery; unknown or malformed authority is refused',()=>{
  const good=boardManagementSnapshot(snapshot());assert.ok(Object.isFrozen(good.boards[0]));assert.ok(Object.isFrozen(good.areas[0]));
  const requested={preferred_entry_id:'physical',boards:[Object.fromEntries(Object.entries(row()).filter(([key])=>key!=='available'))]};
  assert.ok(Object.isFrozen(boardManagementSnapshot(snapshot({recovery:{can_finish:true,requested}})).recovery.requested.boards));
  for(const value of [snapshot({baseline:'x'}),snapshot({api_key:'private'}),snapshot({areas:[{area_id:'living',name:'A',extra:1}]}),snapshot({boards:[{...row(),polling:1}]}),snapshot({boards:[{...row(),device_id:null,area_id:'living'}]}),snapshot({boards:[{...row(),origin:'private'}]}),snapshot({recovery:{can_finish:'yes',requested}}),snapshot({recovery:{can_finish:true,requested:{...requested,boards:[...requested.boards,...requested.boards]}}})])assert.throws(()=>boardManagementSnapshot(value));
});

test('Combined client routes only management commands and recovery requires an explicit recorded baseline',async()=>{
  const calls=[],hass={connection:{},callWS:async command=>{calls.push(command);return snapshot();}},client=new BoardSettingsClient(()=>hass,{management:true});
  await client.read();await client.save({baseline:'a'.repeat(64)});await client.recover('b'.repeat(64),true);
  assert.deepEqual(calls.map(call=>[call.type,call.action]),[['vestahome/board_management','read'],['vestahome/board_management','save'],['vestahome/board_management','keep_current']]);
  assert.deepEqual(JSON.parse(calls[2].settings),{baseline:'b'.repeat(64),confirm:true});
  hass.callWS=async()=>{throw {code:'board_settings_changed',message:'private'};};await assert.rejects(client.save({}));assert.equal(client.uncertain,true);assert.equal(calls.length,3);
});

test('Recovery snapshot keeps Save blocked until an authoritative review is completed',async()=>{
  let reply=snapshot({recovery:{can_finish:false,requested:{preferred_entry_id:null,boards:[]}}});
  const client=new BoardSettingsClient(()=>({connection,callWS:async()=>reply}),{management:true}),connection={};
  await client.read();assert.equal(client.uncertain,true);await assert.rejects(client.save({}));reply=snapshot();await client.recover(reply.baseline,true);assert.equal(client.uncertain,false);
});

test('Combined drafts capture name, Area, reads, appearance and startup together without changing active content',()=>dom(async()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const before=structuredClone(panel.workspace.draft),active=panel.workspace.entryId;
  const fields=panel.fields.get('physical');fields.name.value='Renamed';fields.area.value='living';fields.polling.checked=false;panel.inputs.get('physical').value='White';nodes.get('[data-preferred]').value='playground';
  let saved;panel.client.save=async draft=>{saved=draft;return boardManagementSnapshot(snapshot({revision:'1'}));};await panel.save();
  assert.equal(saved.baseline,'a'.repeat(64));assert.deepEqual(saved.native_after[0],{entry_id:'physical',name:'Renamed',virtual:false,device_id:'device-a',area_id:'living',polling:false});
  assert.equal(saved.appearances[0].appearance,'White');assert.equal(saved.preferred_entry_id,'playground');assert.equal(saved.native_before[0].name,'Physical');assert.equal(panel.workspace.entryId,active);assert.deepEqual(panel.workspace.draft,before);
}));

test('Board editor Cancel restores all native fields; unsaved metadata blocks separate setup actions',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));panel.editing='physical';const fields=panel.fields.get('physical');fields.name.value='Edited';fields.area.value='living';fields.polling.checked=false;panel.inputs.get('physical').value='White';
  assert.equal(panel.dirty(),true);assert.equal(panel.canNativeAction(),false);panel.cancelEditor();assert.equal(panel.dirty(),false);assert.equal(panel.canNativeAction(),true);assert.equal(fields.name.value,'Physical');assert.equal(fields.area.value,'');assert.equal(fields.polling.checked,true);
}));

test('Playground has native Area editing but no physical Test/Delete controls or notification checkbox',()=>dom(()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const cards=nodes.get('[data-board-rows]').children;
  assert.equal(cards[0].children[2].children.filter(child=>child.tagName==='button').length,4);assert.equal(cards[1].children[2].children.filter(child=>child.tagName==='button').length,2);assert.equal(panel.fields.get('playground').area.disabled,false);
  panel.editing='playground';panel.draw();const labels=nodes.get('[data-board-rows]').children[1].children[3].children.find(child=>child.className==='settings-board-editor-fields').children.filter(child=>child.tagName==='label').map(child=>child.textContent);
  assert.ok(labels.includes(T.area));assert.ok(!labels.includes(T.polling));assert.ok(!labels.some(label=>/subscrib|notif/i.test(label)));
}));

test('Invalid local names never dispatch or create an uncertain Save',()=>dom(async()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));panel.fields.get('physical').name.value=' ';panel.client.save=()=>assert.fail('invalid local draft must not dispatch');await panel.save();assert.equal(panel.client.uncertain,false);assert.match(nodes.get('[data-board-error]').textContent,/name/);
}));

test('Connection Test is read-only and leaves drafts and observed stream ownership alone',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[],before=structuredClone(panel.workspace.draft);panel.workspace.hass.callWS=async command=>{calls.push(command);return {current:'ignored response'};};await panel.testConnection(panel.snapshot.boards[0]);assert.deepEqual(calls,[{type:'vestahome/refresh',entry_id:'physical'}]);assert.deepEqual(panel.workspace.draft,before);
}));

test('Delete is explicit, physical-only, one-shot, and fenced against a replaced confirmation snapshot',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>calls.push(args);panel.confirm=async()=>false;await panel.native.remove(panel.snapshot.boards[0]);assert.equal(calls.length,0);
  panel.confirm=async()=>true;panel.open=async()=>{};await panel.native.remove(panel.snapshot.boards[1]);assert.equal(calls.length,0);await panel.native.remove(panel.snapshot.boards[0]);assert.deepEqual(calls,[['DELETE','config/config_entries/entry/physical']]);
  const wait=deferred();panel.confirm=()=>wait.promise;const pending=panel.native.remove(panel.snapshot.boards[0]);panel.snapshot=boardManagementSnapshot(snapshot({baseline:'b'.repeat(64)}));wait.resolve(true);await pending;assert.equal(calls.length,1);
}));

test('Unknown Delete outcome prevents automatic repeat until explicit refresh',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));let count=0;panel.confirm=async()=>true;panel.workspace.hass.callApi=async()=>{count++;throw new Error('private');};await panel.native.remove(panel.snapshot.boards[0]);await panel.native.remove(panel.snapshot.boards[0]);assert.equal(count,1);assert.equal(panel.client.uncertain,true);
}));

test('Native setup starts only the selected integration; late initial flow is cancelled after close',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const wait=deferred(),calls=[];panel.workspace.hass.callApi=(...args)=>{calls.push(args);return args[0]==='POST'?wait.promise:Promise.resolve();};
  const pending=panel.native.begin();panel.native.close();wait.resolve({type:'menu',flow_id:'late-flow'});await pending;assert.deepEqual(calls,[['POST','config/config_entries/flow',{handler:'vestahome'}],['DELETE','config/config_entries/flow/late-flow']]);assert.equal(panel.native.dialog,null);
}));

test('Product choice matches three WPF device cards and a separate Playground action',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;
  actions.show({type:'menu',step_id:'user',flow_id:'type-flow',menu_options:['board','playground']},null);
  const buttons=actions.dialog.querySelectorAll('button'),cards=buttons.filter(button=>button.dataset.setupType);
  assert.deepEqual(cards.map(card=>card.dataset.setupType),['board','note','array']);assert.equal(cards[1].disabled,true);assert.equal(cards[2].disabled,true);assert.equal(cards[1].title,T.unsupported);assert.ok(buttons.some(button=>button.textContent===T.usePlayground));assert.equal(actions.dialog.dataset.setupTypes,'true');
}));

test('Reconfigure leaves stored key blank; only explicit input is submitted and immediately cleared',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return {type:'abort',reason:'reconfigure_successful'};};panel.open=async()=>{};
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.show({type:'form',flow_id:'flow-a',step_id:'reconfigure',data_schema:[{name:'origin',default:'http://synthetic.invalid'}]},panel.snapshot.boards[0]);
  const dialog=actions.dialog,key=actions.key,form=dialog.querySelectorAll('form')[0];assert.equal(key.value,'');assert.equal(key.required,false);assert.equal(key.type,'password');assert.equal(key.autocomplete,'new-password');
  key.value='explicit-synthetic-key';form.onsubmit({preventDefault(){}});assert.equal(key.value,'');await Promise.resolve();assert.deepEqual(calls[0],['POST','config/config_entries/flow/flow-a',{origin:'http://synthetic.invalid',api_key:'explicit-synthetic-key'}]);assert.equal(actions.key,null);
}));

test('Physical setup stages full details before explicit authentication and clears secrets on back',()=>dom(async()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const calls=[];panel.workspace.hass.callApi=async(...args)=>{calls.push(args);return {type:'create_entry'};};panel.open=async()=>{};
  const actions=panel.native;actions.hass=panel.workspace.hass;actions.show({type:'form',flow_id:'flow-a',step_id:'board',data_schema:[{name:'origin',default:'http://synthetic.invalid'}]},null);
  const dialog=actions.dialog,buttons=dialog.querySelectorAll('button'),form=dialog.querySelectorAll('form')[0],local=buttons.find(button=>button.textContent===T.localApi),back=buttons.find(button=>button.textContent===T.back);
  assert.equal(T.back,'back');assert.equal(T.next,'next');assert.equal(form.hidden,true);assert.equal(buttons.find(button=>button.dataset.setupUnavailable==='true').disabled,true);local.onclick();assert.equal(form.children[0].hidden,false);assert.equal(form.children[1].hidden,true);assert.deepEqual(calls,[]);
  const next=buttons.find(button=>button.textContent===T.next),fields=form.querySelectorAll('input'),name=fields.find(field=>field.type==='text'),existing=form.children[1].querySelectorAll('input').find(field=>field.type==='checkbox');name.value='Studio';
  next.onclick();assert.equal(form.children[0].hidden,true);assert.equal(form.children[1].hidden,false);actions.key.value='throw-away-synthetic';back.onclick();assert.equal(actions.key.value,'');assert.deepEqual(calls,[]);
  next.onclick();existing.checked=true;existing.onchange();actions.key.value='explicit-synthetic';form.onsubmit({preventDefault(){}});await Promise.resolve();assert.deepEqual(calls[0],['POST','config/config_entries/flow/flow-a',{origin:'http://synthetic.invalid',name:'Studio',appearance:'Black',area_id:'',polling:true,api_key:'explicit-synthetic'}]);assert.equal(actions.key,null);
}));

test('Newly activated keys require backup acknowledgement and are cleared on close',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;
  actions.show({type:'form',flow_id:'flow-key',step_id:'activated',description_placeholders:{generated_key:'new-synthetic-key'}},null);
  const key=actions.key,save=actions.dialog.querySelectorAll('button').find(button=>button.textContent===T.verify),confirm=actions.dialog.querySelectorAll('input').find(input=>input.type==='checkbox');
  assert.equal(key.readOnly,true);assert.equal(key.type,'password');assert.equal(save.disabled,true);confirm.checked=true;confirm.onchange();assert.equal(save.disabled,false);actions.close();assert.equal(key.value,'');assert.equal(actions.key,null);
}));

test('Uncertain activation aborts the wizard and blocks further changes until refresh',()=>dom(()=>{
  const {panel,nodes}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;actions.show({type:'abort',reason:'activation_uncertain'},null);
  assert.equal(actions.dialog,null);assert.equal(panel.client.uncertain,true);assert.equal(nodes.get('[data-board-error]').textContent,T.activationUnknown);
}));

test('Setup field failures return to editable details and unknown error codes are never echoed',()=>dom(()=>{
  const {panel}=fixture();panel.adopt(boardManagementSnapshot(snapshot()));const actions=panel.native;actions.hass=panel.workspace.hass;actions.setupStage='authentication';actions.setupExisting=true;
  actions.show({type:'form',flow_id:'flow-error',step_id:'board',data_schema:[{name:'origin',default:'http://synthetic.invalid'}],errors:{area_id:'invalid_area'}},null);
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
